/* sona-super-tap: a tap of the Super (Windows) key alone opens the Sona
 * Main Menu, as the Windows key opens the Start menu.
 *
 *     sona-super-tap [COMMAND...]     (sona-session starts it; COMMAND
 *                                      is sona-menu unless given)
 *
 * With SONA_SUPER_TAP_DEBUG=1 set, it writes out each key it sees.
 *
 * It only listens. It watches every key and mouse button (XInput 2 "raw"
 * events, which take nothing away from any program), and when a Super key
 * goes down and comes up again within half a second with nothing else
 * pressed in between, it runs the command. Super held with another key
 * (Super+D, Super+N) is left to whoever that key belongs to.
 *
 * Sona used xcape for this before December 2026. xcape typed a made-up
 * Super+Space for every tap, which the keys program then caught. That
 * made-up key press went to whatever had the keyboard at the time, and
 * xcape has not been looked after since 2018. This program types nothing.
 *
 * While another program holds the whole keyboard (an open menu, a
 * password question, the screen lock), a tap does nothing: the menu could
 * not get the keyboard then anyway.
 */

#include <X11/Xlib.h>
#include <X11/extensions/XInput2.h>
#include <X11/keysym.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <errno.h>
#include <sys/time.h>
#include <sys/wait.h>
#include <unistd.h>

#define TAP_MS 500
/* A Super key down longer than this is taken to have come up unheard. */
#define STALE_MS 5000

static long now_ms(void)
{
    struct timeval tv;
    gettimeofday(&tv, NULL);
    return tv.tv_sec * 1000L + tv.tv_usec / 1000;
}

/* Whether the key is a Super key, at any level of any layout: some
 * keyboard maps have Super on a second key at a second level only. Asked
 * of the X server each time, so a layout changed since start counts. */
static int is_super(Display *dpy, int keycode)
{
    int per = 0, found = 0, low = 0, high = 0;
    XDisplayKeycodes(dpy, &low, &high);
    if (keycode < low || keycode > high)
        return 0;
    KeySym *syms = XGetKeyboardMapping(dpy, (KeyCode)keycode, 1, &per);
    if (!syms)
        return 0;
    for (int i = 0; i < per; i++)
        if (syms[i] == XK_Super_L || syms[i] == XK_Super_R)
            found = 1;
    XFree(syms);
    return found;
}

/* Whether some program holds the whole keyboard (an open menu, the
 * screen lock). Asked a few times over a third of a second: the screen
 * reader holds the keyboard for a moment around each key it looks at, and
 * that is let go of just after the key comes up. A menu holds it for as
 * long as it is open. */
static int keyboard_taken(Display *dpy)
{
    for (int i = 0; i < 6; i++) {
        int r = XGrabKeyboard(dpy, DefaultRootWindow(dpy), False, GrabModeAsync,
                              GrabModeAsync, CurrentTime);
        if (r == GrabSuccess) {
            XUngrabKeyboard(dpy, CurrentTime);
            XFlush(dpy);
            return 0;
        }
        usleep(60000);
    }
    return 1;
}

static void run(char **argv)
{
    pid_t pid = fork();
    if (pid == 0) {
        /* A child of its own, so that this program never waits for it. */
        if (fork() == 0) {
            setsid();
            execvp(argv[0], argv);
            perror(argv[0]);
            _exit(127);
        }
        _exit(0);
    }
    if (pid > 0) {
        int status;
        while (waitpid(pid, &status, 0) < 0 && errno == EINTR)
            ;
    }
}

/* An error from the X server (a key that went away meanwhile, say) is
 * written out, and this program carries on: by default Xlib would end it,
 * and the Super key would stop working until the next log in. */
static int on_error(Display *dpy, XErrorEvent *e)
{
    char text[128];
    XGetErrorText(dpy, e->error_code, text, sizeof text);
    fprintf(stderr, "sona-super-tap: X error: %s\n", text);
    return 0;
}

int main(int argc, char **argv)
{
    static char *menu[] = {"sona-menu", NULL};
    char **command = argc > 1 ? argv + 1 : menu;
    /* SONA_SUPER_TAP_DEBUG=1: every key it sees is written out. */
    int debug = getenv("SONA_SUPER_TAP_DEBUG") != NULL;
    Display *dpy = XOpenDisplay(NULL);
    if (!dpy) {
        fprintf(stderr, "sona-super-tap: no display\n");
        return 1;
    }
    XSetErrorHandler(on_error);
    int opcode, event, error;
    if (!XQueryExtension(dpy, "XInputExtension", &opcode, &event, &error)) {
        fprintf(stderr, "sona-super-tap: the display has no XInput\n");
        return 1;
    }
    /* XInput 2.1 or later: from then on raw events come to this program
     * also while another one has grabbed the key. With 2.0 they did not:
     * after Super+D (the window manager takes Super+D), the Super key's
     * release never came, and the next tap was taken for Super held
     * with another key. */
    int major = 2, minor = 2;
    if (XIQueryVersion(dpy, &major, &minor) != Success || (major == 2 && minor < 1)) {
        fprintf(stderr, "sona-super-tap: the display has no XInput 2.1\n");
        return 1;
    }
    unsigned char mask[XIMaskLen(XI_LASTEVENT)] = {0};
    XISetMask(mask, XI_RawKeyPress);
    XISetMask(mask, XI_RawKeyRelease);
    XISetMask(mask, XI_RawButtonPress);
    XIEventMask em = {XIAllMasterDevices, sizeof(mask), mask};
    XISelectEvents(dpy, DefaultRootWindow(dpy), &em, 1);
    XFlush(dpy);

    int held = 0;          /* the Super key that is down, or 0 */
    int spoiled = 0;       /* something else was pressed meanwhile */
    Time down_at = 0;      /* when it went down, by the X server's clock */
    for (;;) {
        XEvent ev;
        XNextEvent(dpy, &ev);
        XGenericEventCookie *c = &ev.xcookie;
        if (c->type != GenericEvent || c->extension != opcode || !XGetEventData(dpy, c))
            continue;
        XIRawEvent *raw = c->data;
        if (debug)
            fprintf(stderr, "sona-super-tap: event %d key %d%s at %lu, heard at %ld\n",
                    c->evtype, raw->detail, (raw->flags & XIKeyRepeat) ? " (repeat)" : "",
                    (unsigned long)raw->time, now_ms());
        if (c->evtype == XI_RawKeyPress) {
            int super = is_super(dpy, raw->detail);
            if (raw->flags & XIKeyRepeat) {
                /* Held down: not a tap. */
            } else if (super && (!held || raw->detail == held
                                 || (Time)(raw->time - down_at) > STALE_MS)) {
                /* (The held key pressed again, or a Super key "down" for
                 * a long time, is a release that never came: start afresh
                 * rather than miss the taps after it.) */
                held = raw->detail;
                spoiled = 0;
                down_at = raw->time;
            } else if (held) {
                spoiled = 1;
            }
        } else if (c->evtype == XI_RawKeyRelease) {
            if (held && raw->detail == held) {
                /* The time the key really went down and up, not when this
                 * program heard of it: the screen reader may hold keys
                 * back for a moment while it looks at them. */
                int tap = !spoiled && (Time)(raw->time - down_at) <= TAP_MS;
                held = 0;
                if (tap) {
                    if (keyboard_taken(dpy))
                        fprintf(stderr, "sona-super-tap: a tap, while another program "
                                        "holds the keyboard; nothing opened\n");
                    else
                        run(command);
                }
            } else if (held && is_super(dpy, raw->detail)) {
                /* The other Super key, or the same key under another
                 * number: not a tap, and nothing is left held. */
                held = 0;
            }
        } else if (c->evtype == XI_RawButtonPress) {
            if (held)
                spoiled = 1;
        }
        XFreeEventData(dpy, c);
    }
}
