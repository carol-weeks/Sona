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
    int per = 0, found = 0;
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
    int opcode, event, error;
    if (!XQueryExtension(dpy, "XInputExtension", &opcode, &event, &error)) {
        fprintf(stderr, "sona-super-tap: the display has no XInput\n");
        return 1;
    }
    int major = 2, minor = 0;
    if (XIQueryVersion(dpy, &major, &minor) != Success) {
        fprintf(stderr, "sona-super-tap: the display has no XInput 2\n");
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
    long down_at = 0;
    for (;;) {
        XEvent ev;
        XNextEvent(dpy, &ev);
        XGenericEventCookie *c = &ev.xcookie;
        if (c->type != GenericEvent || c->extension != opcode || !XGetEventData(dpy, c))
            continue;
        XIRawEvent *raw = c->data;
        if (debug)
            fprintf(stderr, "sona-super-tap: event %d key %d%s\n", c->evtype, raw->detail,
                    (raw->flags & XIKeyRepeat) ? " (repeat)" : "");
        if (c->evtype == XI_RawKeyPress) {
            if (raw->flags & XIKeyRepeat) {
                /* Held down: not a tap. */
            } else if (!held && is_super(dpy, raw->detail)) {
                held = raw->detail;
                spoiled = 0;
                down_at = now_ms();
            } else if (held) {
                spoiled = 1;
            }
        } else if (c->evtype == XI_RawKeyRelease) {
            if (held && raw->detail == held) {
                int tap = !spoiled && now_ms() - down_at <= TAP_MS;
                held = 0;
                if (tap) {
                    if (keyboard_taken(dpy))
                        fprintf(stderr, "sona-super-tap: a tap, while another program "
                                        "holds the keyboard; nothing opened\n");
                    else
                        run(command);
                }
            }
        } else if (c->evtype == XI_RawButtonPress) {
            if (held)
                spoiled = 1;
        }
        XFreeEventData(dpy, c);
    }
}
