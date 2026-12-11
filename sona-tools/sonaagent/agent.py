"""Agent and Backend: what one coding agent's window says and does that the
others don't. sonaagent/__init__.py describes both; each method here says
what it is for and what the window does with it."""


class Agent:
    """What a window says, for one agent, and the parts that need no
    running program. One for the window's whole life."""

    title = "Agent Window"         # the window's name, in the menu and its title bar
    prgname = "sona-agent"         # the program's name (and the window's class)
    name = "Agent"                 # who works: "Claude is working", "Claude: " before a reply
    program = "Agent"              # the program: "Claude Code is not running"
    command = "agent"              # what is typed in a terminal for it
    source = "Agent"               # whose reply it is, for Linda's agentSpeech add-on
    settings_file = history_file = sessions_file = None     # in ~/.config/sona
    # The permission modes, (key, short name, the line in the list). The
    # first is the one used until another is chosen.
    modes = [("default", "Default", "Default")]
    default_mode = None            # the mode until one is chosen (None: the first)
    mode_label = "_Permission mode: "
    mode_title = "Permission mode"
    # The models offered before the program has said which it has: (key,
    # "Name: what it is"). "default" is the program's own choice.
    models = [("default", "Default")]
    # The Permissions dialog's rules and folders (sonaagent.permissions):
    # a Rules for the agent's own files, or None for no Permissions button.
    permissions = None
    sign_in_label = "Sign _in"
    welcome = ""
    not_signed_in_words = ""
    box_description = "Enter sends. Shift+Enter starts a new line."
    commands_title = "Commands"
    commands_ok = "_Choose"
    # F1's own parts for this agent (sonaagent.window.help_text puts them in).
    help_box = ""          # more lines for "In the message box", each starting with \n
    help_keys = ""         # more lines for "Anywhere in the window", each starting with \n
    help_does = ""         # the first paragraph of "What ... does", ending with \n
    help_needs = ""
    help_buttons = ""

    def backend(self, ui):
        """The Backend for this window."""
        raise NotImplementedError

    def load_settings(self, data):
        """The agent's own settings from its settings file, made safe to
        use: {name: value}. The window's own (folder, model, mode, speak,
        suggest) are read by the window."""
        return {}

    def sign_in_state(self):
        """True when the program is signed in, False when not, None when
        it can't be told. Runs in a thread of its own: nothing of GTK."""
        return None

    def sign_in(self, ui):
        """The Sign in button. True when the window should look every few
        seconds whether signing in is done (sign_in_state)."""
        return False

    def suggest(self, prompt, reply, holder):
        """Suggested follow-ups for a reply: up to three short messages,
        [] when there are none. Runs in a thread of its own. holder[0] is
        to be set to what stops the request: a subprocess.Popen, or a
        function to call."""
        return []

    def changed_words(self, ui, kind):
        """What is said when a setting was changed (kind: "model",
        "mode", or one of the agent's own)."""
        if kind == "model":
            return "Model: " + ui.model_name()
        if kind == "mode":
            return self.mode_title + ": " + ui.mode_name()
        return f"{kind}: {ui.settings.get(kind)}"

    def mode_allowed(self, ui, mode):
        """Whether to go ahead with a permission mode chosen in the list
        (a mode that lets the agent do anything may ask first)."""
        return True

    def model_row(self, ui):
        """More buttons for the row of Model, Permission mode and Folder,
        after Model."""
        return []

    def more_rows(self, ui):
        """More rows of buttons, under the window's own three."""
        return []

    def relabel(self, ui):
        """The agent's own buttons that show a choice say what is chosen."""

    def window_key(self, ui, name, held):
        """A key pressed with Control, Alt or Shift held, anywhere in the
        window. True when it was used. name: GDK's name of the key."""
        return False

    def own_command(self, ui, text):
        """A message typed in the box that the window does itself instead
        of sending it (a slash command the agent's program can't do in the
        way the window runs it, such as Claude Code's /remote-control).
        True when it was done here."""
        return False

    def box_key(self, ui, name, held):
        """Shift+Enter or Control+Enter in the message box. True when the
        agent used it; else a new line is started."""
        return False

    def status_extra(self, ui):
        """F2 while it does not work: what follows "Model: ...". Ends with
        a space."""
        return ""

    def working_extra(self, ui):
        """F2 while it works: more to say, starting with a space."""
        return ""


class Backend:
    """The running agent program, and its language. One for the window's
    whole life; the program itself may be started and ended many times.

    ui is the window (sonaagent.window). Everything the backend tells it
    goes through ui.post(function, ...) when it comes from another thread:
    ui's methods must run in the window's own thread."""

    def __init__(self, ui):
        self.ui = ui

    # ----- what the window asks -----
    def start(self, folder, resume=None):
        """Starts the program for a new conversation in folder, or to carry
        on the conversation numbered resume. Settings are in
        self.ui.settings (model, mode, and the agent's own). Returns None,
        or what went wrong, in words."""
        raise NotImplementedError

    def running(self):
        """Whether the program is running (messages can be sent)."""
        raise NotImplementedError

    def token(self):
        """Something that stays the same while the same program runs and
        changes when it is started again (the window uses it to tell an
        old program from a new one)."""
        return None

    def send(self, text):
        """A message from the person. False if it could not be handed
        over."""
        raise NotImplementedError

    def interrupt(self):
        """Stop the work on the message now. The program is to answer with
        ui.turn_done(); if it hasn't after six seconds, the window ends it
        (end())."""
        raise NotImplementedError

    def end(self):
        """End the program, and what it started, quietly: nothing more is
        to come to the window from it."""
        raise NotImplementedError

    def change(self, kind, value):
        """Change a setting ("model", "mode" or one of the agent's own)
        in the running conversation. Returns "asked" (ui.changed() comes
        later), "done" (taken now) or None (not running; used when it
        starts)."""
        return None

    def handle_request(self, request):
        """A request the backend handed to ui.request() earlier, now that
        it is its turn (one at a time). The backend opens the dialog for
        it (ui.permission_dialog, ui.ask_question, ui.ask_text, ...) and
        answers the program. Dialogs are kept in ui.dialogs by the
        request's number, so that ui.withdraw() can close them."""
        raise NotImplementedError

    def request_id(self, request):
        """The number of a request handed to ui.request()."""
        return None

    def permissions_changed(self):
        """Rules or folders were changed in the Permissions dialog: the
        program is started again, carrying on the conversation, as soon
        as it is not working, so that they count."""
        self.ui.reload_agent()

    def list_conversations(self, done):
        """Earlier conversations, newest first, for Resume: done(list) with
        dicts with id, time (seconds since 1970), folder and title, in the
        window's thread."""
        done([])

    def conversation_text(self, conversation, done):
        """What was said in an earlier conversation (one of the dicts from
        list_conversations): done([("you" or the agent, text)]) in the
        window's thread."""
        done([])

    def command_rows(self):
        """The Commands list: [(key, the line)]."""
        return []

    def command_chosen(self, key):
        """A line of the Commands list was chosen."""

    # ----- what the backend tells the window -----
    # ui.session_started(ident)        the conversation has its number
    # ui.reply_piece(text)             a piece of a reply, as it is written
    # ui.finish_reply(text, aborted)  a whole reply
    # ui.work(said)                    it starts on something not sent from the box
    # ui.tool_line(words, ident, background)
    #                                  the agent does something: words follow
    #                                  "Claude is " (see common.command_words)
    # ui.tool_finished(ident, failed)  a tool with that id finished
    # ui.turn_done(problem, signed_out)
    #                                  the work on a message ended
    # ui.request(request)              the agent asks something (handle_request)
    # ui.withdraw(number)              ... and no longer needs the answer
    # ui.mode_changed(mode)            it went into another permission mode itself
    # ui.changed(kind, value, ok, why) the answer to change()
    # ui.exited(code, said, lost)      the program ended (not after end())
    # ui.note(text, speak), ui.set_status(text), ui.announce(text)
    # ui.models = [...]; ui.relabel()  the models it has
    # ui.signed_in = False             it said it is not signed in
