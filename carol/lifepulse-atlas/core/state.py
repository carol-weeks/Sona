import json
import random


class GameState:
    def __init__(self, data_path):
        with open(data_path, "r") as f:
            self.world_data = json.load(f)

        self.player_name = "Alex"
        self.life_stage = "Adult"
        self.age = 21
        self.day = 1
        self.hour = 8

        self.city_name = "Dothan, AL, USA"
        self.city_info = self.world_data["preset_cities"][self.city_name]
        self.currency = self.city_info["currency"]

        self.energy = 100
        self.mental_health = 85
        self.education_level = "High School / Trade"
        self.school_progress = 0

        self.personal_cash = 1800.0
        self.joint_household_cash = 0.0
        self.credit_score = 640
        self.bank_name = "Regions Bank"
        self.housing = "1-Bedroom Apartment"
        self.monthly_rent = 850.0

        self.carrier = "Verizon Wireless"
        self.phone_plan = "Unlimited Plus"
        self.phone_bill = 80.0
        self.phone_active = True
        self.messages = [
            ("Mom", "Hope your day goes great! Text me tonight before you go to sleep."),
            ("LifePulse Network", f"Welcome to {self.city_name}! Wireless active on {self.carrier}.")
        ]

        self.has_permit = False
        self.has_license = False
        self.vehicle = None
        self.monthly_insurance = 0.0

        self.current_job = None
        self.shifts_worked = 0

        self.partner_name = None
        self.relationship_status = "Single"
        self.relationship_score = 0
        self.living_together = False
        self.shared_finances = False
        self.partner_job = "Graphic Designer"
        self.partner_daily_income = 145.0

        self.is_pregnant = False
        self.pregnancy_mode = None
        self.pregnancy_progress = 0
        self.pregnancy_target = 0
        self.children = []

        self.today_earned = 0.0
        self.today_spent = 0.0
        self.tomorrow_focus = "Balanced Day"
        self.event_log = []

    def log(self, text):
        self.event_log.insert(0, f"[Day {self.day}, {self.format_hour()}] {text}")
        if len(self.event_log) > 40:
            self.event_log.pop()

    def format_hour(self):
        h = self.hour % 24
        suffix = "AM" if h < 12 else "PM"
        disp = 12 if h % 12 == 0 else h % 12
        return f"{disp}:00 {suffix}"

    def configure_new_life(self, name, stage, city_name):
        self.player_name = name.strip() or "Alex"
        self.life_stage = stage
        self.set_city(city_name)

        if stage == "Child":
            self.age = 10
            self.personal_cash = 45.0
            self.education_level = "Elementary School"
            self.housing = "Parents' Family Home"
            self.monthly_rent = 0.0
            self.credit_score = 600
        elif stage == "Teen":
            self.age = 16
            self.personal_cash = 250.0
            self.education_level = "High School"
            self.housing = "Parents' Family Home (Teen Room)"
            self.monthly_rent = 0.0
            self.credit_score = 620
        else:
            self.age = 21
            self.personal_cash = 2200.0
            self.education_level = "High School / Trade"
            self.housing = "Studio Apartment"
            self.monthly_rent = round(850.0 * self.city_info["cost_of_living"], 2)
            self.credit_score = 650

        self.joint_household_cash = 0.0
        self.relationship_status = "Single"
        self.partner_name = None
        self.living_together = False
        self.shared_finances = False
        self.children = []
        self.is_pregnant = False
        self.day = 1
        self.hour = 8
        self.energy = 100
        self.mental_health = 90
        self.today_earned = 0.0
        self.today_spent = 0.0
        self.event_log = []
        self.messages = [
            ("LifePulse Atlas", f"Welcome to {self.city_name}! Connected via {self.carrier}.")
        ]
        self.log(f"Started new life as a {stage} (Age {self.age}) in {self.city_name}.")

    def set_city(self, city_name):
        city_name = city_name.strip() or "Dothan, AL, USA"
        self.city_name = city_name
        if city_name in self.world_data["preset_cities"]:
            self.city_info = self.world_data["preset_cities"][city_name]
        else:
            short = city_name.split(",")[0]
            self.city_info = {
                "currency": "$",
                "driving_age": 16,
                "cost_of_living": 1.0,
                "transit_quality": "Local Bus & Roadways",
                "carriers": [
                    {"name": "T-Mobile", "plan": "Go5G Local", "monthly_cost": 65, "signal": 5},
                    {"name": "Verizon Wireless", "plan": "Unlimited Local", "monthly_cost": 75, "signal": 5},
                    {"name": "AT&T", "plan": "Unlimited Value", "monthly_cost": 65, "signal": 4}
                ],
                "banks": [
                    {"name": f"{short} Community Bank", "min_credit": 550, "apr": 5.5},
                    {"name": "National Metro Credit Union", "min_credit": 580, "apr": 4.8}
                ],
                "mall": f"{short} Town Center Mall",
                "dealership": f"{short} Auto Plaza",
                "schools": [
                    f"{short} High School",
                    f"{short} Community College",
                    f"University of {short}"
                ]
            }
        self.currency = self.city_info["currency"]
        default_carrier = self.city_info["carriers"][0]
        self.carrier = default_carrier["name"]
        self.phone_plan = default_carrier["plan"]
        self.phone_bill = float(default_carrier["monthly_cost"])
        default_bank = self.city_info["banks"][0]
        self.bank_name = default_bank["name"]
        if self.life_stage == "Adult":
            base_rent = 1250.0 if self.living_together else 850.0
            self.monthly_rent = round(base_rent * self.city_info["cost_of_living"], 2)

    def total_available_funds(self):
        if self.shared_finances:
            return self.personal_cash + self.joint_household_cash
        return self.personal_cash

    def spend_money(self, amount, reason):
        amount = round(float(amount), 2)
        if self.total_available_funds() < amount:
            return False, f"Insufficient funds for {reason} ({self.currency}{amount:.2f} needed)."

        if self.shared_finances and self.joint_household_cash >= amount:
            self.joint_household_cash = round(self.joint_household_cash - amount, 2)
        elif self.shared_finances:
            rem = amount - self.joint_household_cash
            self.joint_household_cash = 0.0
            self.personal_cash = round(self.personal_cash - rem, 2)
        else:
            self.personal_cash = round(self.personal_cash - amount, 2)

        self.today_spent = round(self.today_spent + amount, 2)
        self.log(f"Spent {self.currency}{amount:.2f} on {reason}.")
        return True, f"Paid {self.currency}{amount:.2f} for {reason}."

    def earn_money(self, amount, source, to_joint=False):
        amount = round(float(amount), 2)
        if self.shared_finances or to_joint:
            self.joint_household_cash = round(self.joint_household_cash + amount, 2)
        else:
            self.personal_cash = round(self.personal_cash + amount, 2)
        self.today_earned = round(self.today_earned + amount, 2)
        self.log(f"Earned {self.currency}{amount:.2f} from {source}.")

    def advance_time(self, hours, energy_cost=5):
        self.hour += hours
        self.energy = max(0, min(100, self.energy - energy_cost))
        if self.hour >= 22:
            self.log("It is late evening. Open the End-of-Day Questionnaire to wrap up and sleep.")

    def select_job(self, job_dict):
        if self.age < job_dict["min_age"]:
            return False, f"You must be at least age {job_dict['min_age']} for {job_dict['title']}."
        if job_dict["requires_license"] and not self.has_license:
            return False, f"{job_dict['title']} requires a valid Driver's License from the DMV."
        edu_rank = {"None": 0, "Elementary School": 0, "High School": 1, "High School / Trade": 2, "College Degree": 3}
        if edu_rank.get(self.education_level, 0) < edu_rank.get(job_dict["education_required"], 0):
            return False, f"Requires education level: {job_dict['education_required']}."

        self.current_job = job_dict
        self.log(f"Hired as {job_dict['title']} ({self.currency}{job_dict['hourly_pay']}/hr).")
        return True, f"You are now employed as {job_dict['title']}!"

    def work_shift(self):
        if not self.current_job:
            return False, "Select a job in the Job Manager first."
        hours = self.current_job["shift_hours"]
        if self.energy < hours * 5:
            return False, "Too exhausted to work a full shift. Rest or complete your End-of-Day sleep."
        pay = self.current_job["hourly_pay"] * hours
        if self.tomorrow_focus == "Work & Career":
            pay = round(pay * 1.15, 2)
        self.earn_money(pay, f"{self.current_job['title']} shift")
        self.shifts_worked += 1
        self.advance_time(hours, energy_cost=hours * 5)
        return True, f"Worked {hours}h as {self.current_job['title']} and earned {self.currency}{pay:.2f}."

    def study_school(self):
        if self.energy < 15:
            return False, "Not enough energy to study right now."
        gain = 25 if self.tomorrow_focus == "School & Study" else 18
        self.school_progress += gain
        self.advance_time(3, energy_cost=15)
        msg = f"Studied at {self.city_info['schools'][0]}. Progress: {self.school_progress}%."
        if self.school_progress >= 100:
            self.school_progress = 0
            if self.education_level in ("Elementary School", "High School", "None"):
                self.education_level = "High School / Trade"
            elif self.education_level == "High School / Trade":
                self.education_level = "College Degree"
            msg = f"Graduated! New education level: {self.education_level}."
        self.log(msg)
        return True, msg

    def send_text(self, recipient, text):
        if not self.phone_active:
            return False, "Phone service suspended! Pay your carrier bill in the City Directory."
        if not text.strip():
            return False, "Message cannot be empty."
        self.messages.append((f"You -> {recipient}", text.strip()))
        reply = "Thanks for texting! Sounds good to me."
        if self.partner_name and recipient == self.partner_name:
            self.relationship_score = min(100, self.relationship_score + 4)
            reply = f"Love hearing from you, {self.player_name}! Can't wait to spend time together tonight."
        self.messages.append((recipient, reply))
        self.advance_time(1, energy_cost=2)
        self.log(f"Texted {recipient}: '{text.strip()}'")
        return True, f"Sent text to {recipient}."

    def meet_and_date(self):
        if self.age < 16:
            return False, "Focus on school and friends until you're older!"
        if not self.partner_name:
            names = ["Jordan", "Taylor", "Morgan", "Casey", "Riley", "Avery"]
            self.partner_name = random.choice(names)
            self.relationship_status = "Dating"
            self.relationship_score = 45
            self.messages.append((self.partner_name, f"Hey {self.player_name}! Had an awesome time meeting you in {self.city_name}."))
            self.advance_time(2, energy_cost=10)
            self.log(f"Started dating {self.partner_name}!")
            return True, f"You met {self.partner_name} and started dating!"
        else:
            self.relationship_score = min(100, self.relationship_score + 15)
            self.mental_health = min(100, self.mental_health + 6)
            self.advance_time(2, energy_cost=10)
            self.log(f"Went on a date with {self.partner_name} (Relationship: {self.relationship_score}/100).")
            return True, f"Date night with {self.partner_name}! Bond is now {self.relationship_score}/100."

    def get_married_and_merge_household(self):
        if self.age < 18:
            return False, "You must be at least 18 to get married."
        if not self.partner_name:
            return False, "You need to date someone first before getting married."
        if self.relationship_score < 70:
            return False, f"Build your bond with {self.partner_name} to at least 70/100 first (currently {self.relationship_score})."
        if self.relationship_status == "Married":
            return False, f"You are already married to {self.partner_name}!"

        self.relationship_status = "Married"
        self.living_together = True
        self.shared_finances = True
        self.housing = f"Shared 2-Bedroom Home in {self.city_name}"
        self.monthly_rent = round(1250.0 * self.city_info["cost_of_living"], 2)

        partner_savings = 2500.0
        self.joint_household_cash = round(self.joint_household_cash + self.personal_cash + partner_savings, 2)
        self.personal_cash = 0.0
        self.messages.append((self.partner_name, "I'm so happy we're married, moved into our home together, and combined our finances!"))
        self.log(f"Married {self.partner_name}! Moved in together & merged finances into Joint Household Account.")
        return True, f"Congratulations! Married {self.partner_name}, moved into {self.housing}, and merged finances!"

    def start_pregnancy(self, mode):
        if self.relationship_status != "Married":
            return False, "Get married and set up your shared household first!"
        if self.is_pregnant:
            return False, "You are already expecting a baby!"

        self.is_pregnant = True
        self.pregnancy_mode = mode
        self.pregnancy_progress = 0
        self.pregnancy_target = 9 if mode == "9_days" else 270
        label = "9 Days (Fast-Track)" if mode == "9_days" else "9 Months (Realistic - 270 Days)"
        self.log(f"Expecting a baby with {self.partner_name}! Selected pacing: {label}.")
        self.messages.append((self.partner_name, f"We're having a baby! ({label}) Let's prepare the nursery together."))
        return True, f"Expecting a baby! Pregnancy timer set to {label}."

    def care_for_child_together(self):
        if not self.children:
            return False, "You don't have children yet."
        if self.energy < 12:
            return False, "Too tired right now—get some rest first."
        for child in self.children:
            child["care_score"] = min(100, child["care_score"] + 15)
        self.relationship_score = min(100, self.relationship_score + 5)
        self.mental_health = min(100, self.mental_health + 8)
        self.advance_time(2, energy_cost=12)
        names = ", ".join(c["name"] for c in self.children)
        self.log(f"Co-parented with {self.partner_name}: fed, read to, and played with {names}.")
        return True, f"You and {self.partner_name} spent quality parenting time with {names}!"

    def complete_end_of_day(self, mood, goodnight_contact, tomorrow_focus):
        self.tomorrow_focus = tomorrow_focus

        if mood == "Great & Energized":
            self.mental_health = min(100, self.mental_health + 10)
        elif mood == "Stressed / Overwhelmed":
            self.mental_health = max(10, self.mental_health - 5)

        if goodnight_contact and goodnight_contact != "Nobody":
            self.messages.append((f"You -> {goodnight_contact}", "Goodnight! Talk to you tomorrow."))
            if self.partner_name and goodnight_contact == self.partner_name:
                self.relationship_score = min(100, self.relationship_score + 3)

        self.day += 1
        self.hour = 8
        self.energy = 100
        if tomorrow_focus == "Rest & Self-Care":
            self.mental_health = min(100, self.mental_health + 12)

        if self.relationship_status == "Married" and self.shared_finances:
            spouse_pay = self.partner_daily_income
            if tomorrow_focus == "Family & Parenting":
                spouse_pay = round(spouse_pay * 1.05, 2)
            self.joint_household_cash = round(self.joint_household_cash + spouse_pay, 2)
            self.log(f"Spouse {self.partner_name} deposited {self.currency}{spouse_pay:.2f} into Joint Household Account.")

        if self.day % 30 == 0:
            total_bills = self.monthly_rent + self.phone_bill + self.monthly_insurance
            if total_bills > 0:
                ok, _ = self.spend_money(total_bills, "Monthly Rent, Phone Plan & Insurance")
                if not ok:
                    self.phone_active = False
                    self.credit_score = max(300, self.credit_score - 25)
                    self.log("Missed monthly bills! Phone service suspended and credit score dropped.")
                else:
                    self.phone_active = True
                    self.credit_score = min(850, self.credit_score + 5)

        birth_announcement = None
        if self.is_pregnant:
            self.pregnancy_progress += 1
            if self.pregnancy_progress >= self.pregnancy_target:
                self.is_pregnant = False
                baby_name = random.choice(["Emma", "Liam", "Noah", "Olivia", "Lucas", "Mia"])
                self.children.append({
                    "name": baby_name,
                    "age_days": 0,
                    "care_score": 85,
                    "stage": "Newborn"
                })
                birth_announcement = f"BABY BORN! You and {self.partner_name} welcomed baby {baby_name} into your household!"
                self.log(birth_announcement)
                self.messages.append((self.partner_name, f"Welcome to the world, baby {baby_name}! We are parents!"))
            else:
                self.log(f"Pregnancy Progress: Day {self.pregnancy_progress} of {self.pregnancy_target}.")

        for child in self.children:
            child["age_days"] += 1
            child["care_score"] = max(20, child["care_score"] - 8)
            if child["age_days"] >= 30:
                child["stage"] = "Toddler"
            if child["age_days"] >= 120:
                child["stage"] = "School-Age Child"

        if self.day % 365 == 0:
            self.age += 1
            if self.age >= 18 and self.life_stage != "Adult":
                self.life_stage = "Adult"
            elif self.age >= 13 and self.life_stage == "Child":
                self.life_stage = "Teen"
            self.log(f"Happy Birthday! You are now {self.age} years old ({self.life_stage}).")

        summary = (
            f"Day {self.day} started! Focus: {tomorrow_focus}. "
            f"Yesterday Earned: {self.currency}{self.today_earned:.2f}, Spent: {self.currency}{self.today_spent:.2f}."
        )
        if birth_announcement:
            summary = birth_announcement + " " + summary

        self.today_earned = 0.0
        self.today_spent = 0.0
        return summary
