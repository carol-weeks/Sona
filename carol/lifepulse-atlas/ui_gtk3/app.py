import subprocess
import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Atk", "1.0")
from gi.repository import Gtk

from core.state import GameState


def set_a11y(widget, name, description=None):
    acc = widget.get_accessible()
    if acc:
        acc.set_name(name)
        if description:
            acc.set_description(description)


def announce_text(widget, text):
    """Sona: have the screen reader say a line now. Linda does not read a
    label whose text or name changes, so the line is sent as an
    accessibility announcement, as Sona's own programs do; spd-say is only
    for where no announcement can be sent."""
    try:
        widget.get_accessible().emit("announcement", text)
        return
    except Exception:
        pass
    try:
        subprocess.Popen(["spd-say", "-P", "message", "--", text],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        pass


def readable(label):
    """Sona: a label the Tab key stops on, so a screen reader user can go
    back to it and hear it again."""
    label.set_selectable(True)
    label.set_can_focus(True)
    return label


def play_cue(event_id="message-new-instant"):
    try:
        subprocess.Popen(
            ["canberra-gtk-play", "-i", event_id],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL
        )
    except Exception:
        pass


class NewLifeDialog(Gtk.Dialog):
    def __init__(self, parent, preset_cities):
        super().__init__(title="LifePulse Atlas - Start Your Life", transient_for=parent, flags=0)
        self.add_buttons(Gtk.STOCK_OK, Gtk.ResponseType.OK)
        # Sona: Enter in the name box starts the life.
        self.set_default_response(Gtk.ResponseType.OK)
        self.set_default_size(460, 340)

        box = self.get_content_area()
        box.set_spacing(10)
        box.set_margin_top(12)
        box.set_margin_bottom(12)
        box.set_margin_start(12)
        box.set_margin_end(12)

        intro = Gtk.Label(label="Welcome to LifePulse Atlas. Choose your starting life stage and where in the world you want to live.")
        intro.set_line_wrap(True)
        readable(intro)
        box.pack_start(intro, False, False, 0)

        name_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        name_lbl = Gtk.Label(label="Your Name:")
        self.name_entry = Gtk.Entry()
        self.name_entry.set_text("Alex")
        self.name_entry.set_activates_default(True)
        name_lbl.set_mnemonic_widget(self.name_entry)  # Sona: label and box belong together
        set_a11y(self.name_entry, "Character Name", "Enter your character's first name")
        name_box.pack_start(name_lbl, False, False, 0)
        name_box.pack_start(self.name_entry, True, True, 0)
        box.pack_start(name_box, False, False, 0)

        stage_lbl = Gtk.Label(label="Starting Life Stage:")
        stage_lbl.set_xalign(0)
        box.pack_start(stage_lbl, False, False, 0)

        self.rb_child = Gtk.RadioButton.new_with_label_from_widget(None, "Child (Age 10 - School, Allowance, Childhood)")
        self.rb_teen = Gtk.RadioButton.new_with_label_from_widget(self.rb_child, "Teen (Age 16 - High School, Starter Jobs, Driver's Permit)")
        self.rb_adult = Gtk.RadioButton.new_with_label_from_widget(self.rb_child, "Adult (Age 21 - Apartment, Full Careers, Marriage & Family)")
        self.rb_adult.set_active(True)

        box.pack_start(self.rb_child, False, False, 0)
        box.pack_start(self.rb_teen, False, False, 0)
        box.pack_start(self.rb_adult, False, False, 0)

        city_lbl = Gtk.Label(label="Where in the World Do You Want to Live? (Pick preset or type any city):")
        city_lbl.set_xalign(0)
        box.pack_start(city_lbl, False, False, 0)
        city_lbl_for = city_lbl

        self.city_combo = Gtk.ComboBoxText.new_with_entry()
        for c in preset_cities:
            self.city_combo.append_text(c)
        self.city_combo.set_active(0)
        set_a11y(self.city_combo, "City and Country Selector", "Choose a preset city or type any city in the world")
        # Sona: the box typed in, which takes the focus, gets the name too.
        set_a11y(self.city_combo.get_child(), "City and Country", "Choose a preset city or type any city in the world")
        city_lbl_for.set_mnemonic_widget(self.city_combo)  # Sona
        box.pack_start(self.city_combo, False, False, 0)

        self.show_all()

    def get_choices(self):
        stage = "Adult"
        if self.rb_child.get_active():
            stage = "Child"
        elif self.rb_teen.get_active():
            stage = "Teen"
        return self.name_entry.get_text(), stage, self.city_combo.get_active_text()


class EndOfDayDialog(Gtk.Dialog):
    def __init__(self, parent, state: GameState):
        super().__init__(title=f"LifePulse Atlas - End of Day {state.day} Questionnaire", transient_for=parent, flags=0)
        self.add_buttons("Finish Day & Sleep", Gtk.ResponseType.OK, "Cancel", Gtk.ResponseType.CANCEL)
        self.set_default_size(500, 420)

        box = self.get_content_area()
        box.set_spacing(10)
        box.set_margin_top(12)
        box.set_margin_bottom(12)
        box.set_margin_start(12)
        box.set_margin_end(12)

        recap = Gtk.Label(
            label=(
                f"Daily Wrap-Up for {state.player_name} ({state.city_name})\n"
                f"Earned Today: {state.currency}{state.today_earned:.2f} | "
                f"Spent Today: {state.currency}{state.today_spent:.2f} | "
                f"Total Household Funds: {state.currency}{state.total_available_funds():.2f}"
            )
        )
        recap.set_line_wrap(True)
        recap.set_xalign(0)
        # Sona: the label's name is its text, so the screen reader reads the
        # figures; "Daily Financial Summary" is said as its description.
        recap.get_accessible().set_description("Daily Financial Summary")
        readable(recap)
        box.pack_start(recap, False, False, 0)

        q1_lbl = Gtk.Label(label="1. How did today feel overall?")
        q1_lbl.set_xalign(0)
        box.pack_start(q1_lbl, False, False, 0)

        self.mood_great = Gtk.RadioButton.new_with_label_from_widget(None, "Great & Energized (+Mental Health)")
        self.mood_okay = Gtk.RadioButton.new_with_label_from_widget(self.mood_great, "Steady & Normal")
        self.mood_stressed = Gtk.RadioButton.new_with_label_from_widget(self.mood_great, "Stressed / Overwhelmed")
        self.mood_okay.set_active(True)
        box.pack_start(self.mood_great, False, False, 0)
        box.pack_start(self.mood_okay, False, False, 0)
        box.pack_start(self.mood_stressed, False, False, 0)

        q2_lbl = Gtk.Label(label="2. Who do you want to send a goodnight text to before bed?")
        q2_lbl.set_xalign(0)
        box.pack_start(q2_lbl, False, False, 0)

        self.contact_combo = Gtk.ComboBoxText()
        contacts = ["Mom", "Best Friend", "Nobody"]
        if state.partner_name:
            contacts.insert(0, state.partner_name)
        for c in contacts:
            self.contact_combo.append_text(c)
        self.contact_combo.set_active(0)
        set_a11y(self.contact_combo, "Goodnight Text Recipient")
        box.pack_start(self.contact_combo, False, False, 0)

        q3_lbl = Gtk.Label(label="3. What is your main focus for tomorrow?")
        q3_lbl.set_xalign(0)
        box.pack_start(q3_lbl, False, False, 0)

        self.focus_combo = Gtk.ComboBoxText()
        for f in ["Balanced Day", "Work & Career (+15% Shift Pay)", "School & Study (+Study Boost)", "Family & Parenting", "Rest & Self-Care"]:
            self.focus_combo.append_text(f)
        self.focus_combo.set_active(0)
        set_a11y(self.focus_combo, "Tomorrow Main Focus")
        box.pack_start(self.focus_combo, False, False, 0)

        self.show_all()

    def get_answers(self):
        mood = "Steady & Normal"
        if self.mood_great.get_active():
            mood = "Great & Energized"
        elif self.mood_stressed.get_active():
            mood = "Stressed / Overwhelmed"

        focus_raw = self.focus_combo.get_active_text()
        focus = focus_raw.split(" (")[0]
        return mood, self.contact_combo.get_active_text(), focus


class LifePulseAtlasWindow(Gtk.ApplicationWindow):
    def __init__(self, app, data_path):
        super().__init__(application=app, title="LifePulse Atlas - Real-Life World Simulator")
        self.set_default_size(900, 640)
        self.state = GameState(data_path)

        accel = Gtk.AccelGroup()
        self.add_accel_group(accel)

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        root.set_margin_top(10)
        root.set_margin_bottom(10)
        root.set_margin_start(10)
        root.set_margin_end(10)
        self.add(root)

        self.status_label = Gtk.Label()
        self.status_label.set_xalign(0)
        self.status_label.set_line_wrap(True)
        # Sona: as the recap above, the name stays the text itself.
        self.status_label.get_accessible().set_description("Character and Household Status Bar")
        readable(self.status_label)
        root.pack_start(self.status_label, False, False, 0)

        self.announce_label = Gtk.Label(label="Welcome to LifePulse Atlas. Use Tab or Alt+1 through Alt+7 to navigate Smartphone Apps.")
        self.announce_label.set_xalign(0)
        self.announce_label.set_line_wrap(True)
        set_a11y(self.announce_label, "Latest Action Feedback")
        readable(self.announce_label)
        root.pack_start(self.announce_label, False, False, 0)

        self.notebook = Gtk.Notebook()
        set_a11y(self.notebook, "LifePulse Smartphone Apps")
        root.pack_start(self.notebook, True, True, 0)

        self._build_home_tab()
        self._build_jobs_tab()
        self._build_city_tab()
        self._build_dmv_tab()
        self._build_family_tab()
        self._build_messages_tab()
        self._build_log_tab()

        for i in range(self.notebook.get_n_pages()):
            key, mod = Gtk.accelerator_parse(f"<Alt>{i+1}")
            accel.connect(key, mod, Gtk.AccelFlags.VISIBLE, lambda a, b, c, d, idx=i: self.notebook.set_current_page(idx))

        self.show_all()
        self.prompt_new_life()
        self.refresh_ui()

    def announce(self, text, sound="message-new-instant"):
        self.announce_label.set_text(text)
        set_a11y(self.announce_label, f"Announcement: {text}")
        announce_text(self, text)  # Sona: said aloud, not only shown
        play_cue(sound)

    def prompt_new_life(self):
        dlg = NewLifeDialog(self, list(self.state.world_data["preset_cities"].keys()))
        resp = dlg.run()
        if resp == Gtk.ResponseType.OK:
            name, stage, city = dlg.get_choices()
            self.state.configure_new_life(name, stage, city)
            self.rebuild_city_widgets()
            self.refresh_ui()
            self.announce(f"Started new life in LifePulse Atlas as {name}, {stage}, living in {self.state.city_name}.")
        dlg.destroy()

    def _build_home_tab(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        box.set_margin_top(10)
        box.set_margin_start(10)
        box.set_margin_end(10)

        self.home_summary = Gtk.Label()
        self.home_summary.set_xalign(0)
        self.home_summary.set_line_wrap(True)
        readable(self.home_summary)
        box.pack_start(self.home_summary, False, False, 0)

        btn_work = Gtk.Button(label="Work Current Job Shift")
        set_a11y(btn_work, "Work Current Job Shift")
        btn_work.connect("clicked", self.on_work_shift)
        box.pack_start(btn_work, False, False, 0)

        btn_study = Gtk.Button(label="Attend School / Study at Local College (+3 hrs)")
        set_a11y(btn_study, "Attend School or College")
        btn_study.connect("clicked", self.on_study)
        box.pack_start(btn_study, False, False, 0)

        btn_eod = Gtk.Button(label="End Day & Open Nightly Questionnaire (Sleep)")
        set_a11y(btn_eod, "End Day and Open Nightly Questionnaire")
        btn_eod.connect("clicked", self.on_end_of_day)
        box.pack_start(btn_eod, False, False, 0)

        btn_new = Gtk.Button(label="Start New Life / Change Starting Age or Country")
        set_a11y(btn_new, "Start New Life")
        btn_new.connect("clicked", lambda _: self.prompt_new_life())
        box.pack_start(btn_new, False, False, 0)

        self.notebook.append_page(box, Gtk.Label(label="1. Home & Schedule"))

    def _build_jobs_tab(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.set_margin_top(10)
        box.set_margin_start(10)
        box.set_margin_end(10)

        lbl = Gtk.Label(label="Job Manager: Select a career path available in your city.")
        lbl.set_xalign(0)
        box.pack_start(lbl, False, False, 0)

        self.job_list = Gtk.ListBox()
        set_a11y(self.job_list, "Available Jobs List")
        for job in self.state.world_data["jobs"]:
            row = Gtk.ListBoxRow()
            row.job_data = job
            txt = (
                f"{job['title']} | {job['employer_type']} | "
                f"Pay: {job['hourly_pay']}/hr ({job['shift_hours']}h) | "
                f"Min Age: {job['min_age']} | License: {'Yes' if job['requires_license'] else 'No'} | "
                f"Edu: {job['education_required']}"
            )
            r_lbl = Gtk.Label(label=txt)
            r_lbl.set_xalign(0)
            r_lbl.set_margin_top(6)
            r_lbl.set_margin_bottom(6)
            r_lbl.set_margin_start(6)
            row.add(r_lbl)
            set_a11y(row, txt)
            self.job_list.add(row)

        box.pack_start(self.job_list, True, True, 0)

        btn_apply = Gtk.Button(label="Select & Start Selected Job")
        set_a11y(btn_apply, "Select and Start Selected Job")
        btn_apply.connect("clicked", self.on_select_job)
        box.pack_start(btn_apply, False, False, 0)

        self.notebook.append_page(box, Gtk.Label(label="2. Job Manager"))

    def _build_city_tab(self):
        self.city_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.city_box.set_margin_top(10)
        self.city_box.set_margin_start(10)
        self.city_box.set_margin_end(10)

        self.city_header = Gtk.Label()
        self.city_header.set_xalign(0)
        self.city_header.set_line_wrap(True)
        readable(self.city_header)
        self.city_box.pack_start(self.city_header, False, False, 0)

        c_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        carrier_lbl = Gtk.Label(label="Wireless Carrier:")
        c_box.pack_start(carrier_lbl, False, False, 0)
        self.carrier_combo = Gtk.ComboBoxText()
        carrier_lbl.set_mnemonic_widget(self.carrier_combo)  # Sona
        set_a11y(self.carrier_combo, "Local Wireless Carrier Selector")
        c_box.pack_start(self.carrier_combo, True, True, 0)
        btn_carrier = Gtk.Button(label="Switch Phone Carrier")
        btn_carrier.connect("clicked", self.on_switch_carrier)
        c_box.pack_start(btn_carrier, False, False, 0)
        self.city_box.pack_start(c_box, False, False, 0)

        b_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        bank_lbl = Gtk.Label(label="Local Bank:")
        b_box.pack_start(bank_lbl, False, False, 0)
        self.bank_combo = Gtk.ComboBoxText()
        bank_lbl.set_mnemonic_widget(self.bank_combo)  # Sona
        set_a11y(self.bank_combo, "Local Bank Selector")
        b_box.pack_start(self.bank_combo, True, True, 0)
        btn_bank = Gtk.Button(label="Open Account at Bank")
        btn_bank.connect("clicked", self.on_switch_bank)
        b_box.pack_start(btn_bank, False, False, 0)
        self.city_box.pack_start(b_box, False, False, 0)

        self.btn_mall = Gtk.Button(label="Visit Local Shopping Mall (Shop & Boost Mood - $60)")
        self.btn_mall.connect("clicked", self.on_visit_mall)
        self.city_box.pack_start(self.btn_mall, False, False, 0)

        m_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        move_lbl = Gtk.Label(label="Relocate Anywhere in the World:")
        m_box.pack_start(move_lbl, False, False, 0)
        self.relocate_entry = Gtk.Entry()
        move_lbl.set_mnemonic_widget(self.relocate_entry)  # Sona
        self.relocate_entry.set_placeholder_text("Enter city, state, or country (e.g., Dallas, TX, USA or Tokyo, Japan)")
        set_a11y(self.relocate_entry, "Relocate City Input")
        m_box.pack_start(self.relocate_entry, True, True, 0)
        btn_move = Gtk.Button(label="Move City ($500)")
        btn_move.connect("clicked", self.on_relocate)
        m_box.pack_start(btn_move, False, False, 0)
        self.city_box.pack_start(m_box, False, False, 0)

        self.rebuild_city_widgets()
        self.notebook.append_page(self.city_box, Gtk.Label(label="3. Atlas, Carriers & Mall"))

    def rebuild_city_widgets(self):
        self.carrier_combo.remove_all()
        for c in self.state.city_info["carriers"]:
            self.carrier_combo.append_text(f"{c['name']} - {c['plan']} ({self.state.currency}{c['monthly_cost']}/mo)")
        self.carrier_combo.set_active(0)

        self.bank_combo.remove_all()
        for b in self.state.city_info["banks"]:
            self.bank_combo.append_text(f"{b['name']} (Min Credit: {b['min_credit']})")
        self.bank_combo.set_active(0)

        self.btn_mall.set_label(f"Visit {self.state.city_info['mall']} (Shop & Boost Mood - {self.state.currency}60)")

    def _build_dmv_tab(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.set_margin_top(10)
        box.set_margin_start(10)
        box.set_margin_end(10)

        self.dmv_status = Gtk.Label()
        self.dmv_status.set_xalign(0)
        readable(self.dmv_status)
        box.pack_start(self.dmv_status, False, False, 0)

        btn_permit = Gtk.Button(label="Take DMV Written Permit Test ($25)")
        btn_permit.connect("clicked", self.on_take_permit_test)
        box.pack_start(btn_permit, False, False, 0)

        btn_road = Gtk.Button(label="Take DMV Driving Road Test ($40)")
        btn_road.connect("clicked", self.on_take_road_test)
        box.pack_start(btn_road, False, False, 0)

        lbl_car = Gtk.Label(label="Local Car Dealership Inventory:")
        lbl_car.set_xalign(0)
        box.pack_start(lbl_car, False, False, 0)

        self.car_list = Gtk.ListBox()
        set_a11y(self.car_list, "Dealership Vehicles List")
        for v in self.state.world_data["vehicles"]:
            row = Gtk.ListBoxRow()
            row.vehicle_data = v
            txt = f"{v['name']} | Price: {v['price']} | Monthly Insurance: {v['monthly_insurance']}/mo"
            r_lbl = Gtk.Label(label=txt)
            r_lbl.set_xalign(0)
            r_lbl.set_margin_top(6)
            r_lbl.set_margin_bottom(6)
            r_lbl.set_margin_start(6)
            row.add(r_lbl)
            set_a11y(row, txt)
            self.car_list.add(row)
        box.pack_start(self.car_list, True, True, 0)

        btn_buy_car = Gtk.Button(label="Buy Selected Vehicle from Dealership")
        btn_buy_car.connect("clicked", self.on_buy_vehicle)
        box.pack_start(btn_buy_car, False, False, 0)

        self.notebook.append_page(box, Gtk.Label(label="4. DMV & Dealership"))

    def _build_family_tab(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.set_margin_top(10)
        box.set_margin_start(10)
        box.set_margin_end(10)

        self.family_status = Gtk.Label()
        self.family_status.set_xalign(0)
        self.family_status.set_line_wrap(True)
        readable(self.family_status)
        box.pack_start(self.family_status, False, False, 0)

        btn_date = Gtk.Button(label="Meet Someone / Go on a Date (+2 hrs)")
        btn_date.connect("clicked", self.on_date)
        box.pack_start(btn_date, False, False, 0)

        btn_marry = Gtk.Button(label="Get Married, Live Together & Share Finances (Requires 70+ Bond)")
        btn_marry.connect("clicked", self.on_marry)
        box.pack_start(btn_marry, False, False, 0)

        preg_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        btn_preg_9d = Gtk.Button(label="Have a Baby (9-Day Fast-Track Pregnancy)")
        btn_preg_9d.connect("clicked", lambda _: self.on_pregnancy("9_days"))
        btn_preg_9m = Gtk.Button(label="Have a Baby (9-Month Realistic Pregnancy)")
        btn_preg_9m.connect("clicked", lambda _: self.on_pregnancy("9_months"))
        preg_box.pack_start(btn_preg_9d, True, True, 0)
        preg_box.pack_start(btn_preg_9m, True, True, 0)
        box.pack_start(preg_box, False, False, 0)

        btn_parent = Gtk.Button(label="Raise & Care for Children Together with Spouse (+2 hrs)")
        btn_parent.connect("clicked", self.on_raise_child)
        box.pack_start(btn_parent, False, False, 0)

        self.notebook.append_page(box, Gtk.Label(label="5. Marriage & Family"))

    def _build_messages_tab(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.set_margin_top(10)
        box.set_margin_start(10)
        box.set_margin_end(10)

        self.msg_view = Gtk.TextView()
        self.msg_view.set_editable(False)
        self.msg_view.set_wrap_mode(Gtk.WrapMode.WORD)
        set_a11y(self.msg_view, "Cell Phone Text Message History")
        # Sona: in a scrolled box, so a long history does not make the
        # window taller than the screen.
        sw = Gtk.ScrolledWindow()
        sw.add(self.msg_view)
        box.pack_start(sw, True, True, 0)

        send_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.msg_to = Gtk.ComboBoxText.new_with_entry()
        self.msg_to.append_text("Mom")
        self.msg_to.append_text("Best Friend")
        self.msg_contacts = ["Mom", "Best Friend"]
        self.msg_to.set_active(0)
        set_a11y(self.msg_to, "Text Recipient")
        set_a11y(self.msg_to.get_child(), "Text Recipient")  # Sona: the box typed in

        self.msg_entry = Gtk.Entry()
        self.msg_entry.set_placeholder_text("Type your text message here...")
        set_a11y(self.msg_entry, "Text Message Input")

        btn_send = Gtk.Button(label="Send Text")
        btn_send.connect("clicked", self.on_send_text)

        send_box.pack_start(self.msg_to, False, False, 0)
        send_box.pack_start(self.msg_entry, True, True, 0)
        send_box.pack_start(btn_send, False, False, 0)
        box.pack_start(send_box, False, False, 0)

        self.notebook.append_page(box, Gtk.Label(label="6. Cell Phone Texts"))

    def _build_log_tab(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.set_margin_top(10)
        box.set_margin_start(10)
        box.set_margin_end(10)

        self.log_view = Gtk.TextView()
        self.log_view.set_editable(False)
        self.log_view.set_wrap_mode(Gtk.WrapMode.WORD)
        set_a11y(self.log_view, "Life Event History Log")
        sw = Gtk.ScrolledWindow()  # Sona: as above
        sw.add(self.log_view)
        box.pack_start(sw, True, True, 0)

        self.notebook.append_page(box, Gtk.Label(label="7. Life Event Log"))

    def on_work_shift(self, _):
        _, msg = self.state.work_shift()
        self.refresh_ui()
        self.announce(msg)

    def on_study(self, _):
        _, msg = self.state.study_school()
        self.refresh_ui()
        self.announce(msg)

    def on_select_job(self, _):
        row = self.job_list.get_selected_row()
        if not row:
            self.announce("Select a job from the list first.")
            return
        _, msg = self.state.select_job(row.job_data)
        self.refresh_ui()
        self.announce(msg)

    def on_switch_carrier(self, _):
        idx = self.carrier_combo.get_active()
        if idx >= 0:
            c = self.state.city_info["carriers"][idx]
            self.state.carrier = c["name"]
            self.state.phone_plan = c["plan"]
            self.state.phone_bill = float(c["monthly_cost"])
            self.state.phone_active = True
            self.state.log(f"Switched cell phone service to {c['name']} ({c['plan']}).")
            self.refresh_ui()
            self.announce(f"Switched carrier to {c['name']} ({self.state.currency}{c['monthly_cost']}/month).")

    def on_switch_bank(self, _):
        idx = self.bank_combo.get_active()
        if idx >= 0:
            b = self.state.city_info["banks"][idx]
            if self.state.credit_score < b["min_credit"]:
                self.announce(f"{b['name']} requires a credit score of {b['min_credit']}.")
                return
            self.state.bank_name = b["name"]
            self.state.log(f"Opened checking & household account at {b['name']}.")
            self.refresh_ui()
            self.announce(f"Now banking with {b['name']}.")

    def on_visit_mall(self, _):
        ok, msg = self.state.spend_money(60, f"shopping at {self.state.city_info['mall']}")
        if ok:
            self.state.mental_health = min(100, self.state.mental_health + 10)
            self.state.advance_time(2, energy_cost=8)
        self.refresh_ui()
        self.announce(msg)

    def on_relocate(self, _):
        new_city = self.relocate_entry.get_text().strip()
        if not new_city:
            self.announce("Enter a city name to move to.")
            return
        ok, msg = self.state.spend_money(500, f"relocating to {new_city}")
        if ok:
            self.state.set_city(new_city)
            self.rebuild_city_widgets()
            msg = f"Moved to {self.state.city_name}! Local carriers, banks, and schools updated."
        self.refresh_ui()
        self.announce(msg)

    def on_take_permit_test(self, _):
        if self.state.age < self.state.city_info["driving_age"]:
            self.announce(f"Minimum driving age in {self.state.city_name} is {self.state.city_info['driving_age']}.")
            return
        ok, msg = self.state.spend_money(25, "DMV Written Permit Test fee")
        if not ok:
            self.announce(msg)
            return

        score = 0
        for i, q in enumerate(self.state.world_data["dmv_questions"], 1):
            dlg = Gtk.Dialog(title=f"DMV Written Question {i}", transient_for=self, flags=0)
            dlg.add_buttons(Gtk.STOCK_OK, Gtk.ResponseType.OK)
            box = dlg.get_content_area()
            box.set_spacing(8)
            box.set_margin_top(10)
            box.set_margin_start(10)
            box.set_margin_end(10)
            lbl = Gtk.Label(label=q["question"])
            lbl.set_line_wrap(True)
            readable(lbl)  # Sona: Tab can go back to the question
            box.pack_start(lbl, False, False, 0)
            rbs = []
            for opt in q["options"]:
                rb = Gtk.RadioButton.new_with_label_from_widget(rbs[0] if rbs else None, opt)
                rbs.append(rb)
                box.pack_start(rb, False, False, 0)
            dlg.show_all()
            lbl.grab_focus()  # Sona: GTK would put the focus on the first answer, so the question went unheard
            lbl.select_region(0, 0)
            dlg.run()
            chosen = next((idx for idx, rb in enumerate(rbs) if rb.get_active()), 0)
            if chosen == q["answer_index"]:
                score += 1
            dlg.destroy()

        if score >= 2:
            self.state.has_permit = True
            res = f"Passed DMV Written Test ({score}/3)! You earned your Learner's Permit."
        else:
            res = f"Scored {score}/3 on the DMV Written Test. Study road rules and try again!"
        self.state.log(res)
        self.refresh_ui()
        self.announce(res)

    def on_take_road_test(self, _):
        if not self.state.has_permit:
            self.announce("Pass the DMV Written Permit Test first!")
            return
        ok, msg = self.state.spend_money(40, "DMV Road Test fee")
        if not ok:
            self.announce(msg)
            return

        score = 0
        for i, sc in enumerate(self.state.world_data["road_test_scenarios"], 1):
            dlg = Gtk.Dialog(title=f"DMV Road Test Scenario {i}", transient_for=self, flags=0)
            dlg.add_buttons(Gtk.STOCK_OK, Gtk.ResponseType.OK)
            box = dlg.get_content_area()
            box.set_spacing(8)
            box.set_margin_top(10)
            box.set_margin_start(10)
            box.set_margin_end(10)
            lbl = Gtk.Label(label=sc["prompt"])
            lbl.set_line_wrap(True)
            readable(lbl)  # Sona: Tab can go back to the question
            box.pack_start(lbl, False, False, 0)
            rbs = []
            for opt in sc["options"]:
                rb = Gtk.RadioButton.new_with_label_from_widget(rbs[0] if rbs else None, opt)
                rbs.append(rb)
                box.pack_start(rb, False, False, 0)
            dlg.show_all()
            lbl.grab_focus()  # Sona: GTK would put the focus on the first answer, so the question went unheard
            lbl.select_region(0, 0)
            dlg.run()
            chosen = next((idx for idx, rb in enumerate(rbs) if rb.get_active()), 0)
            if chosen == sc["answer_index"]:
                score += 1
            dlg.destroy()

        if score == len(self.state.world_data["road_test_scenarios"]):
            self.state.has_license = True
            res = "Passed the DMV Road Test! You now have your full Driver's License!"
        else:
            res = "Road Test not passed—practice safe merging and crosswalk stops and retry."
        self.state.log(res)
        self.refresh_ui()
        self.announce(res)

    def on_buy_vehicle(self, _):
        if not self.state.has_license:
            self.announce("You need your Driver's License before buying a car at the dealership.")
            return
        row = self.car_list.get_selected_row()
        if not row:
            self.announce("Select a vehicle from the dealership list first.")
            return
        v = row.vehicle_data
        ok, msg = self.state.spend_money(v["price"], f"{v['name']} at {self.state.city_info['dealership']}")
        if ok:
            self.state.vehicle = v["name"]
            self.state.monthly_insurance = float(v["monthly_insurance"])
        self.refresh_ui()
        self.announce(msg)

    def on_date(self, _):
        _, msg = self.state.meet_and_date()
        # Sona: added once; every date used to add the name to the list again.
        if self.state.partner_name and self.state.partner_name not in self.msg_contacts:
            self.msg_contacts.append(self.state.partner_name)
            self.msg_to.append_text(self.state.partner_name)
        self.refresh_ui()
        self.announce(msg)

    def on_marry(self, _):
        _, msg = self.state.get_married_and_merge_household()
        self.refresh_ui()
        self.announce(msg)

    def on_pregnancy(self, mode):
        _, msg = self.state.start_pregnancy(mode)
        self.refresh_ui()
        self.announce(msg)

    def on_raise_child(self, _):
        _, msg = self.state.care_for_child_together()
        self.refresh_ui()
        self.announce(msg)

    def on_send_text(self, _):
        to = self.msg_to.get_active_text()
        body = self.msg_entry.get_text()
        ok, msg = self.state.send_text(to, body)
        if ok:
            self.msg_entry.set_text("")
        self.refresh_ui()
        self.announce(msg)

    def on_end_of_day(self, _):
        dlg = EndOfDayDialog(self, self.state)
        resp = dlg.run()
        if resp == Gtk.ResponseType.OK:
            mood, contact, focus = dlg.get_answers()
            summary = self.state.complete_end_of_day(mood, contact, focus)
            self.refresh_ui()
            self.announce(summary, sound="alarm-clock-elapsed")
        dlg.destroy()

    def refresh_ui(self):
        s = self.state
        c = s.currency
        funds_str = (
            f"Joint Household Account: {c}{s.joint_household_cash:.2f} (Personal: {c}{s.personal_cash:.2f})"
            if s.shared_finances
            else f"Personal Cash: {c}{s.personal_cash:.2f}"
        )
        self.status_label.set_text(
            f"LifePulse Atlas | {s.player_name} | {s.life_stage} (Age {s.age}) | Day {s.day}, {s.format_hour()} | "
            f"{s.city_name} | {funds_str} | Energy: {s.energy}% | Mental Health: {s.mental_health}%"
        )

        job_str = f"{s.current_job['title']} ({c}{s.current_job['hourly_pay']}/hr)" if s.current_job else "Unemployed (Visit Tab 2: Job Manager)"
        lic_str = "Full Driver's License" if s.has_license else ("Learner's Permit" if s.has_permit else "None")
        car_str = s.vehicle if s.vehicle else "None (Using Local Transit/Walking)"
        self.home_summary.set_text(
            f"Housing: {s.housing} ({c}{s.monthly_rent:.2f}/mo)\n"
            f"Education: {s.education_level} (Progress: {s.school_progress}%)\n"
            f"Job: {job_str}\n"
            f"Driver's License: {lic_str} | Vehicle: {car_str}\n"
            f"Phone Service: {s.carrier} - {s.phone_plan} ({'Active' if s.phone_active else 'SUSPENDED'})\n"
            f"Bank: {s.bank_name} | Credit Score: {s.credit_score}\n"
            f"Tomorrow's Focus: {s.tomorrow_focus}"
        )

        ci = s.city_info
        self.city_header.set_text(
            f"Current City: {s.city_name} | Transit: {ci['transit_quality']} | Driving Age: {ci['driving_age']}\n"
            f"Local Mall: {ci['mall']} | Car Dealership: {ci['dealership']}\n"
            f"Local Schools & Colleges: {', '.join(ci['schools'])}"
        )

        self.dmv_status.set_text(
            f"DMV Status -> Permit: {'Yes' if s.has_permit else 'No'} | "
            f"Full License: {'Yes' if s.has_license else 'No'} | Vehicle: {car_str}"
        )

        if s.relationship_status == "Married":
            preg_str = (
                f"Expecting Baby ({s.pregnancy_mode.replace('_', ' ')}): Day {s.pregnancy_progress}/{s.pregnancy_target}"
                if s.is_pregnant
                else "Not currently pregnant"
            )
            kids_str = (
                "; ".join(f"{k['name']} ({k['stage']}, Age {k['age_days']}d, Care: {k['care_score']}%)" for k in s.children)
                if s.children
                else "No children yet"
            )
            self.family_status.set_text(
                f"Married to {s.partner_name} (Bond: {s.relationship_score}/100)\n"
                f"Household: Living Together in {s.housing}\n"
                f"Shared Finances: Active — Spouse ({s.partner_job}) contributes {c}{s.partner_daily_income:.2f}/day to Joint Account\n"
                f"Pregnancy Status: {preg_str}\n"
                f"Children Raised Together: {kids_str}"
            )
        elif s.partner_name:
            self.family_status.set_text(
                f"Dating {s.partner_name} (Bond: {s.relationship_score}/100)\n"
                f"Reach 70/100 bond and age 18+ to get married, move in together, share finances, and start a family!"
            )
        else:
            self.family_status.set_text("Relationship Status: Single. Meet someone to start dating!")

        msg_buf = self.msg_view.get_buffer()
        msg_buf.set_text("\n".join(f"{sender}: {body}" for sender, body in s.messages))

        log_buf = self.log_view.get_buffer()
        log_buf.set_text("\n".join(s.event_log))
