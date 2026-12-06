# LifePulse Atlas

**LifePulse Atlas** is a blind-accessible, keyboard-driven real-life simulation app built natively for **NixOS + GTK3 + ATK/Orca**.

## Quick Launch on NixOS
1. Extract `lifepulse-atlas-nixos.zip`
2. Open a terminal inside the `lifepulse-atlas-nixos` folder and run:
```bash
./run.sh
```
Or launch directly with Nix Flakes:
```bash
nix --extra-experimental-features "nix-command flakes" run .
```

## Key Features
- **Start at Any Life Stage:** Begin as a **Child (Age 10)**, **Teen (Age 16)**, or **Adult (Age 21)**.
- **Live Anywhere in the World:** Choose preset cities or enter any city/country globally, complete with local wireless carriers (**T-Mobile, Verizon, AT&T**, etc.), banks, malls, car dealerships, schools/colleges, and local employers.
- **Job Manager & DMV:** Select your career path, pass the **DMV Written Permit Test** and **Road Test**, and buy vehicles from local dealerships.
- **Marriage, Shared Household & Co-Parenting:** Get married, move into the same home together, combine finances into a **Joint Household Account**, choose a **9-Day** or **9-Month** pregnancy, and raise children together.
- **Nightly End-of-Day Questionnaire:** Wrap up every day by logging your mood, sending a goodnight text, setting tomorrow's focus, and reviewing household earnings/spending.
- **Orca & Keyboard Accessibility:** Full GTK3/ATK accessibility labels, `Alt+1` through `Alt+7` tab shortcuts, and `libcanberra` audio feedback cues.
