# SmartGreenHouse

**Academic Research Reimplementation | Fuzzy Logic | Python | Streamlit**

## Overview

SmartGreenHouse is a university project that studies and reimplements aspects of the research paper:

*Application of Fuzzy logic and IoT in a small-scale Smart Greenhouse System* (2024).

Our goal was to understand the approach described in the paper and build our own software implementation for educational and research purposes. The current implementation includes fuzzy-logic-based control functions and an interactive greenhouse simulation built with Streamlit.

This repository is a student team's reimplementation. It does not claim authorship of the original research, methodology, or scientific contributions.

## What We Implemented

The current codebase contains two main parts:

### 1. Fuzzy Logic Controllers (fuzzy_logic.py)

- Triangular and trapezoidal membership functions.
- A Mamdani fuzzy inference system.
- Centroid-based defuzzification.
- Fuzzy control outputs for:
  - Cooling fan speed based on temperature error.
  - Ventilation based on humidity error.
  - Water pump speed based on soil-moisture error.
  - LED power based on light-level error.

The controller functions return normalized output values, generally between 0 and 1.

### 2. Interactive Greenhouse Simulation (simulation.py)

The Streamlit application provides an interactive interface for experimenting with the simulated greenhouse.

**User-adjustable inputs include:**

- Target temperature.
- Target relative humidity.
- Target light intensity.
- Target soil moisture.
- Outdoor temperature and humidity.
- Sunlight intensity.
- Manual fan, water-pump, and LED controls.

**The simulation models:**

- Indoor temperature changes through simplified heating and cooling calculations.
- Relative humidity changes through evaporation and ventilation.
- Soil-moisture changes through irrigation and evaporation.
- Light-level changes through sunlight and artificial lighting.

The interface displays the current greenhouse state and plots the history of temperature, air humidity, soil moisture, and light intensity. Matplotlib charts adapt to the Streamlit light or dark theme.

## Presentations

- [English presentation](presentation.html)
- [ارائه فارسی: کنترل فازی و شبیه‌سازی گلخانه هوشمند](presentation-fa.html)

Both presentations cover the same project scope, implemented controllers, simulation model, dashboard, and limitations. The English version contains 11 slides; the Persian version retains its original 16-slide layout.

## Technologies and Dependencies

- Python
- NumPy
- Streamlit
- Matplotlib
- arabic-reshaper
- python-bidi

## Running the Project

1. Clone this repository:

   ```bash
   git clone https://github.com/Ashkan-Ghasemi/SmartGreenHouse.git
   cd SmartGreenHouse
   ```

2. Install the dependencies:

   ```bash
   pip install -r requirements.txt
   ```

3. Make sure the files are named and placed as follows:

   ```text
   SmartGreenHouse/
   ├── fuzzy_logic.py
   ├── simulation.py
   └── README.md
   ```

4. Start the Streamlit application:

   ```bash
   streamlit run simulation.py
   ```

## Repository Structure

```text
SmartGreenHouse/
├── fuzzy_logic.py       # Membership functions and fuzzy controllers
├── simulation.py        # Streamlit greenhouse simulation
├── requirements.txt     # Python dependencies
├── presentation.html    # English presentation
├── presentation-fa.html  # Persian presentation
└── README.md            # Project documentation
```

## Research Reference

**Thomopoulos, V., Tolis, F., Blounas, T.-F., Tsipianitis, D., & Kavga, A. (2024).**

*Application of Fuzzy logic and IoT in a small-scale Smart Greenhouse System.*

**Smart Agricultural Technology, 8**, Article 100446.

https://doi.org/10.1016/j.atech.2024.100446

Please consult the publisher's page for the original article and its applicable license and reuse terms.

## Project Team

This project was collaboratively developed by:

- **Amir Ashkan Ghasemi**
- **Matin Matbouei**
- **Ali Bakhtarian**

## Academic Context

- **Institution:** Islamic Azad University, South Tehran Branch
- **Course:** Computational Intelligence
- **Instructor:** Dr. Afshari
- **Project type:** Academic research reimplementation

## Scope and Limitations

This repository currently provides a **software simulation**. The code shown here does not implement a physical IoT deployment or direct communication with greenhouse sensors and actuators.

The environmental behavior is represented through simplified simulation equations. Therefore, simulation outputs should be interpreted as results of this software model, not as measurements from a real greenhouse or proof of exact experimental reproduction.

The implementation may differ from the original paper in details, assumptions, parameter values, or system behavior. These differences should be considered when comparing results.

## Attribution and Research Integrity

The original research, its methodology, and its scientific contributions are credited to the authors listed above.

The student team independently studied the publication and implemented a software version for academic learning. The code in this repository is our implementation and should not be confused with source code released by the original paper's authors.

This project does not claim to introduce a new scientific method or to reproduce every aspect of the original experimental setup.

## Disclaimer

This project is intended for educational and academic research purposes. It is not a validated, production-ready greenhouse control system.
