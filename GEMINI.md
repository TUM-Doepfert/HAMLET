# HAMLET Project Overview

This document provides a comprehensive overview of the HAMLET project, its structure, and development conventions to be used as a guide for future interactions.

## Project Overview

HAMLET (Hierarchical Agent-based Markets for Local Energy Trading) is an open-source Python-based toolbox for the agent-based development and testing of energy market applications, with a focus on local interactions at the distribution level. It is designed for researchers to investigate the interactions between market participants and the impact of different market designs on the technical and economic performance of energy systems.

### Main Technologies

*   **Programming Language:** Python 3.11
*   **Core Libraries:**
    *   **Optimization:** Gurobi, Linopy, PyOptInterface
    *   **Data Science & Machine Learning:** Pandas, Polars, NumPy, Scikit-learn, TensorFlow
    *   **Power Systems:** Pandapower, PVLib, Windpowerlib
    *   **Data Engineering:** DuckDB, PyArrow
*   **Environment Management:** Conda and Pip

## Project Architecture

The project is structured into three main components:

*   **Creator:** Responsible for setting up the simulation scenario, including the grid, agents, and market.
*   **Executor:** Responsible for running the simulation and executing the market clearing and agent actions.
*   **Analyzer:** Responsible for analyzing the simulation results.

The core logic is contained within the `hamlet` directory, with subdirectories for each of the main components. The project also includes a `configs` directory for storing scenario configurations, an `examples` directory with Jupyter notebooks to demonstrate usage, and a `tests` directory for unit and integration tests.

### Configuration

Scenarios are configured using a set of YAML files, typically located in a subdirectory within the `configs` directory. The main configuration files are:

*   `setup.yaml`: Configures the simulation's time settings, location, and paths for input data, scenarios, and results.
*   `grids.yaml`: Configures the electricity, heat, and hydrogen grids. For the electricity grid, it defines the powerflow model, whether the grid is active, and how the grid is generated (from a file or a topology). It also allows for the application of grid restrictions, such as the German §14a EnWG.
*   `markets.yaml`: Defines the different market types (continuous, intraday, day-ahead, etc.) and their parameters. For each market, it specifies whether the market is active, the market type, the clearing mechanism, the timing of the market, and the pricing for the retailer.
*   `agents.yaml`: Defines the configuration for different types of agents, such as single-family homes (SFH), commercial, trading, services, and public (CTSP), and industry. For each agent type, it's possible to configure general parameters, assets, sizing, forecasting methods, the Energy Management System (EMS), and market participation strategies.

### Creator

The `Creator` class, located in `hamlet/creator/setup.py`, is responsible for creating a new scenario from configuration files. It reads the YAML configuration files and generates the necessary files and folder structure for the scenario. The `Creator` uses the `Agents`, `Grids`, and `Markets` classes from the corresponding subdirectories to create the agent, grid, and market files for the scenario.

### Executor (Deep Dive)

The `hamlet/executor` directory is the core component responsible for running the simulation. It orchestrates the execution of agents, markets, and grids for each timestep.

#### `Executor` Class (`hamlet/executor/setup.py`)

*   **Purpose**: Main orchestrator for the simulation run.
*   **Initialization**: Sets up paths, initializes `AgentTaskExecutioner` and `MarketTaskExecutioner`.
*   **Workflow**: `setup()` -> `execute()` -> `cleanup()`.
    *   `setup()`: Loads general configuration, timetable, and sets up the `Database`.
    *   `execute()`: Main simulation loop. Iterates through timesteps, executes agent and market tasks, and then simulates the grid. It handles potential grid issues by re-simulating if necessary (up to `max_iteration`).
    *   `cleanup()`: Saves the final database state.
*   **Key Components**: Uses `Database` for data management, `AgentTaskExecutioner` and `MarketTaskExecutioner` for parallel task execution, and `Grid` for grid simulation.

#### Agent Execution (`hamlet/executor/agents`)

*   **`AgentBase` (`agent_base.py`)**:
    *   Base class for all agents, providing common execution logic.
    *   **Methods**: `execute()` (orchestrates `apply_grid_commands`, `get_forecasts`, `set_controllers`, `create_bids_offers`), `apply_grid_commands` (updates agent data based on grid restrictions), `get_forecasts` (uses agent's `forecaster`), `set_controllers` (runs agent's `Controller` instances), `create_bids_offers` (uses `Trading` to generate market bids/offers).
*   **`Agent` and `AgentFactory` (`agent.py`)**:
    *   `AgentFactory` uses a mapping to create specific agent instances (e.g., `Sfh`, `Ctsp`, `Industry`) based on `agent_type`.
    *   `Agent` class is a wrapper that delegates execution to the specific agent instance created by the factory.
*   **Specific Agent Classes (e.g., `sfh.py`, `ctsp.py`)**:
    *   These classes inherit from `AgentBase` and primarily set their `agent_type`. They can override or extend `AgentBase` methods for specific agent behaviors, though `sfh.py` and `ctsp.py` currently use the base implementation.

#### Market Execution (`hamlet/executor/markets`)

*   **`MarketBase` (`market_base.py`)**:
    *   Base class for all markets, defining an `execute` method that must be implemented by subclasses.
*   **`Market` and `MarketFactory` (`market.py`)**:
    *   `MarketFactory` uses a mapping to create specific market instances (e.g., `ElectricityMarket`, `FlexibilityMarket`) based on `market_type`.
    *   `Market` class is a wrapper that delegates execution to the specific market instance.
*   **`ElectricityMarket` (`electricity.py`)**:
    *   Concrete implementation for electricity market clearing.
    *   **Initialization**: Sets up market data, tasks, database, and initializes result tables.
    *   **Execution**: Orchestrates market clearing and settlement actions based on configuration.
    *   **Key Logic**: Handles `ex-ante` clearing (ex-post is not yet implemented), `periodic double auction` (PDA) method (no clearing and community clearing are also options), and `uniform pricing` (discriminatory pricing not yet implemented). It processes bids/offers, determines cleared/uncleared trades, and applies grid fees and levies.

#### Grid Simulation (`hamlet/executor/grids`)

*   **`GridBase` (`grid_base.py`)**:
    *   Base class for all grids, defining an `execute` method that must be implemented by subclasses.
*   **`Grid` class (`grid.py`)**:
    *   Acts as a factory to create specific grid instances (e.g., `Electricity`, `Heat`, `Hydrogen`) based on `grid_type`.
    *   Delegates execution to the specific grid instance.
*   **`Electricity` class (`electricity.py`)**:
    *   Concrete implementation for electricity grid simulation.
    *   **Initialization**: Sets up grid database, tasks, powerflow method, and restrictions.
    *   **Execution**: Writes agent setpoints to grid, calculates powerflow using `pandapower`, applies grid restrictions (e.g., §14a EnWG), and writes results back to the grid database.
    *   **Key Logic**: Uses `pandapower` for powerflow calculations (AC or DC).

#### Database Utilities (`hamlet/executor/utilities/database`)

*   **`Database` (`database.py`)**:
    *   Centralized data store for the simulation.
    *   **Initialization**: Sets up scenario paths.
    *   **Setup**: Loads general config, registers regions and grids.
    *   **Data Access/Posting**: Provides methods to `get` and `post` data for agents, markets, and grids.
    *   **Bids/Offers**: Aggregates bids and offers from agents.
    *   **Saving**: Saves the entire database state.
*   **`AgentDB` (`agent_db.py`)**: Manages data for a single agent (account, plants, meters, timeseries, setpoints, forecasts, bids/offers). Handles loading and saving of agent-specific data.
*   **`GridDB` and `ElectricityGridDB` (`grid_db.py`)**:
    *   `GridDB` is the base class for grid data management.
    *   `ElectricityGridDB` specifically handles `pandapower` grid objects and their results. It can create grids from files or topologies and assigns plants to agents. It also includes methods for checking inflexible load ownership and assigning plants.
    *   `HeatGridDB` and `HydrogenGridDB` are currently placeholders.

#### Controller Utilities (`hamlet/executor/utilities/controller`)

*   **`ControllerBase` (`controller_base.py`)**: Base class for all controllers, defining a `run` method to be implemented by subclasses.
*   **`Controller` (`controller.py`)**: Factory class for creating `Rtc` (real-time) or `Fbc` (forecast-based) controller instances.
*   **Real-Time Controllers (`rtc` subdirectory)**:
    *   **`RtcBase` (`rtc_base.py`)**: Base class for real-time controllers.
        *   **Initialization**: Sets up agent, market, and timetable data for the current timestep.
        *   **Solution Processing**: `process_solution` updates agent's setpoints, SOCs, and meters based on controller output.
        *   **Abstract Methods**: `get_available_plants`, `run`, `get_solution` must be implemented by subclasses.
    *   **`Rtc` (`rtc.py`)**: Factory class for creating specific real-time controller implementations (e.g., `Linopy`, `POI`, `RuleBased`).
    *   **Optimization-Based RTC (`rtc/optim` subdirectory)**:
        *   **`OptimBase` (`optim_base.py`)**: Base class for optimization-based real-time controllers.
            *   Extends `RtcBase`.
            *   **Initialization**: Creates the optimization model, plant objects, and market objects. Defines variables, constraints, and objective.
            *   **Abstract Methods**: `get_model`, `get_available_plants`, `get_market_class`, `get_solution`, `define_variables`, `define_constraints`, `define_objective`, `apply_grid_commands` (some with default empty implementations).
        *   **`Linopy` (`rtc/optim/linopy/optim_linopy.py`)**: Concrete implementation of an optimization-based real-time controller using the `linopy` library.
            *   **Initialization**: Handles model loading/creation, sets up grid commands.
            *   **Methods**: Implements all abstract methods from `OptimBase` to define `linopy` variables, constraints (including energy balance), and objective function. Solves the `linopy` model and processes the solution. Applies grid commands by adjusting model variable bounds.
        *   **`LinopyComps` and Plant/Market Subclasses (`rtc/optim/linopy/components.py`)**: Base class and specific implementations for components (plants, markets) that interact with `linopy` for RTC. They define variables and constraints for individual components.
    *   **Rule-Based RTC (`rtc/rb` subdirectory)**:
        *   **`RuleBased` (`rule_based.py`)**: Placeholder for a rule-based real-time controller. Currently raises `NotImplementedError()`.
*   **Forecast-Based Controllers (`fbc` subdirectory)**:
    *   **`FbcBase` (`fbc_base.py`)**: Base class for forecast-based controllers.
        *   **Initialization**: Sets up agent, market, and timetable data, and defines the `horizon` for the forecast-based control. **Crucially, it filters the `forecasts` to only include data within the defined `horizon` from the current `timestamp`.**
        *   **Solution Processing**: `process_solution` updates agent's setpoints based on controller output.
        *   **Abstract Methods**: `run`, `get_available_plants`, `get_solution` must be implemented by subclasses.
    *   **`Fbc` (`fbc.py`)**: Factory class for creating specific forecast-based controller implementations (e.g., `Linopy`, `POI`, `RuleBased`, `ReinforcementLearning`).
    *   **Model Predictive Control (MPC) (`fbc/mpc` subdirectory)**:
        *   **`MpcBase` (`mpc_base.py`)**: Base class for model predictive control (MPC) based forecast-based controllers.
            *   Extends `FbcBase`.
            *   **Initialization**: Creates the optimization model, plant objects, and market objects. Defines variables, constraints, and objective. Passes `forecasts` and `timesteps` to market and plant objects.
            *   **Abstract Methods**: `get_model`, `get_market_class`, `define_variables`, `define_constraints`, `define_objective`.
        *   **`Linopy` (`fbc/mpc/linopy/mpc_linopy.py`)**: Concrete implementation of an MPC controller using the `linopy` library.
            *   **Initialization**: Handles model loading/creation.
            *   **Methods**: Implements abstract methods from `MpcBase` to define `linopy` variables, constraints (including energy balance over the horizon), and objective function. Solves the `linopy` model and processes the solution.
        *   **`LinopyComps` and Plant/Market Subclasses (`fbc/mpc/linopy/components.py`)**: Base class and specific implementations for components that interact with `linopy` for MPC. All variables are defined with `coords=[self.timesteps]` to represent their evolution over the forecast horizon. Includes detailed SOC dynamics and operational modes.
        *   **`POI` (`fbc/mpc/poi/mpc_poi.py`)**: Concrete implementation of an MPC controller using the `PyOptInterface` (POI) library (Gurobi).
            *   **Initialization**: Initializes Gurobi environment and model.
            *   **Methods**: Implements abstract methods from `MpcBase` to define POI variables, constraints (including energy balance over the horizon), and objective function. Solves the Gurobi model and processes the solution.
        *   **`POIComps` and Plant/Market Subclasses (`fbc/mpc/poi/components.py`)**: Base class and specific implementations for components that interact with POI for MPC. Variables are defined as arrays of Gurobi variables for each timestep. Constraints are added using `model.add_linear_constraint` for each timestep.
    *   **Rule-Based FBC (`fbc/rb` subdirectory)**:
        *   **`RuleBased` (`rule_based.py`)**: Placeholder for a rule-based forecast-based controller. Currently raises `NotImplementedError()`.
    *   **Reinforcement Learning FBC (`fbc/rl` subdirectory)**:
        *   **`ReinforcementLearning` (`reinforcement_learning.py`)**: Placeholder for a reinforcement learning forecast-based controller. Currently raises `NotImplementedError()`.

#### Forecasting Utilities (`hamlet/executor/utilities/forecasts`)

*   **`Forecaster` (`forecaster.py`)**:
    *   **Purpose**: Manages and generates forecasts for an agent's plants and market interactions.
    *   **Initialization**: Sets up data and placeholders.
    *   **`init_forecaster`**: Main setup method, calls `__assign_config_dict`, `__init_general_data`, `__prepare_train_data`, `__assign_models`.
    *   **`update_forecaster`**: Allows updating training data for specific plants/markets.
    *   **`make_all_forecasts`**: Core method for generating forecasts for all configured plants and markets for a given timestep. Handles model refitting.
    *   **Private Methods**: Handle configuration assignment, general data initialization, training data preparation (for markets and plants), feature preparation (from weather and time), and summarizing forecasts.
*   **`ModelBase` and Specific Forecast Models (`models.py`)**:
    *   **`ModelBase`**: Base class for all forecast models, defining `__init__`, `fit` (optional), `predict` (abstract), and `update_train_data`.
    *   **Specific Models**: Implement various forecasting strategies:
        *   `PerfectModel`: Returns actual future data.
        *   `NaiveModel`: Uses data from a previous day with an offset.
        *   `AverageModel`: Uses the average of data from previous days.
        *   `SmoothedModel`: Uses a moving average of future values.
        *   `SARMAModel`: Placeholder for Seasonal ARIMA (NotImplementedError).
        *   `RandomForest`: Implements `sklearn.ensemble.RandomForestRegressor`.
        *   `CNNModel`: Implements a Convolutional Neural Network using Keras.
        *   `RNNModel`: Implements a Recurrent Neural Network (LSTM) using Keras.
        *   `ARIMAModel`: Placeholder for ARIMA using `sktime` (NotImplementedError).
        *   `WeatherModel`: Generates forecasts for PV and wind power using `pvlib` and `windpowerlib` based on weather data. Includes placeholders for HP.
        *   `ArrivalModel`: Specific for EV availability and energy consumption, providing perfect forecast if available, else zero.

#### Grid Restrictions Utilities (`hamlet/executor/utilities/grid_restrictions`)

*   **`GridRestrictionBase` (`grid_restriction_base.py`)**:
    *   Base class for all grid restrictions, defining an `execute` method that must be implemented by subclasses.
*   **`GridRestriction` (`grid_restriction.py`)**:
    *   Factory class for creating specific grid restriction instances (e.g., `EnWG14a`).
*   **`EnWG14a` (`enwg_14a.py`)**:
    *   Implements the German §14a EnWG grid restriction.
    *   **`execute`**: Orchestrates the calculation of variable grid fees and the application of direct power control.
    *   **`__check_if_update_variable_grid_fees`**: Determines if variable grid fees need updating.
    *   **`__calculate_variable_grid_fees`**: Calculates variable grid fees for each bus based on combined loading, using `pandapower.timeseries` and `networkx`.
    *   **`__check_overloads`**: Checks for transformer and line overloads.
    *   **`__calculate_direct_power_control`**: Applies direct power control (individual device control or EMS control) when overloads are detected.
    *   **`__individual_device_control`**: Implements prioritized curtailment for batteries, EVs, and heat pumps.
    *   **`__control_via_ems`**: Calculates total reducible power for an agent and sends a single command to the EMS.
    *   **`__calculate_shortest_path_to_trafo`**: Helper to find shortest paths in the grid topology.

### Design Choices Analysis: Executor Component

#### 1. Component-Based Architecture (`agents`, `markets`, `grids`)

*   **Design:** The `executor` is divided into three distinct components, each responsible for a specific part of the simulation.
*   **Pros:**
    *   **Modularity & Maintainability:** This separation of concerns makes the codebase easier to understand, maintain, and extend. New functionalities can be added to the relevant component without affecting the others.
    *   **Reusability:** Individual components can be reused in different simulation scenarios.
    *   **Parallel Development:** Different developers can work on different components simultaneously.
*   **Cons:**
    *   **Complexity of Interactions:** The interactions between components can be complex to manage, especially when adding new components or functionalities.
    *   **Data Sharing:** Sharing data between components can be challenging and requires a well-defined data exchange mechanism. The current implementation relies on the centralized `Database` class, which can become a bottleneck.

#### 2. Factory Pattern

*   **Design:** The use of factories (`AgentFactory`, `MarketFactory`, `GridFactory`, `Controller`, `Trading`) to create instances of different component types.
*   **Pros:**
    *   **Flexibility & Extensibility:** This pattern allows for the easy addition of new component types (e.g., a new agent type or a new market clearing mechanism) without modifying the core logic.
    *   **Decoupling:** The client code is decoupled from the concrete implementation of the components, which makes the code more flexible and easier to maintain.
*   **Cons:**
    *   **Increased Abstraction:** The factory pattern can add an extra layer of abstraction, which might make the code harder to follow for developers who are not familiar with this design pattern.

#### 3. Centralized Database (`Database` class)

*   **Design:** A single `Database` class acts as a central data store for the entire simulation.
*   **Pros:**
    *   **Data Consistency:** A centralized database ensures that all components have access to the same data, which helps to maintain data consistency throughout the simulation.
    *   **Data Accessibility:** The database provides a single point of access for all simulation data, which simplifies data management.
*   **Cons:**
    *   **Performance Bottleneck:** The centralized database can become a performance bottleneck in large-scale simulations with a high volume of data transactions.
    *   **Single Point of Failure:** If the database fails, the entire simulation will be affected.

#### 4. Optimization Frameworks (`linopy` and `PyOptInterface`)

*   **Design:** The use of both `linopy` and `PyOptInterface` for optimization-based controllers.
*   **Pros:**
    *   **Flexibility:** This provides flexibility in choosing the optimization framework based on the specific needs of the controller.
    *   **State-of-the-Art Solvers:** The integration with Gurobi allows for the use of a state-of-the-art solver for complex optimization problems.
*   **Cons:**
    *   **Dependency:** The project has a dependency on external optimization frameworks, which need to be installed and configured separately.
    *   **Learning Curve:** Developers need to be familiar with the chosen optimization framework to implement new controllers.

### Analyzer

The `Analyzer` class, located in `hamlet/analyzer/setup.py`, is responsible for analyzing the simulation results. It uses `AgentPlotter`, `GridPlotter`, and `MarketPlotter` classes to process the raw simulation data and generate plots for the agents, grids, and markets, respectively.

## Building and Running

### Installation

1.  **Clone the repository:**
    ```bash
    git clone https://github.com/tum-ewk/hamlet.git
    ```
2.  **Create a conda environment:**
    ```bash
    conda env create -f env.yml
    ```
3.  **Activate the environment:**
    ```bash
    conda activate hamlet
    ```
4.  **Install a solver:** HAMLET requires a solver for optimization. Gurobi is recommended. Follow the instructions in the `README.md` to install and configure the solver.

### Running the Project

The project is run by executing the `run.py` script or by using the example Jupyter notebooks in the `examples` directory.

To run a specific scenario, you can use the `run.py` script with the path to the scenario configuration file:

```bash
python run.py --scenario <path_to_scenario_config>
```

### Testing

The project includes a `tests` directory with unit and integration tests. To run the tests, you can use the `pytest` command:

```bash
pytest
```

## Development Conventions

### Coding Style

The project follows the PEP 8 style guide for Python code. The code is well-documented with docstrings and comments.

### Data Handling

The project uses both Pandas and Polars for data manipulation. Polars is preferred for larger datasets due to its performance benefits. Data is stored in various formats, including CSV, Excel, and Feather.

### Configuration

Scenarios are configured using YAML files. The `config_templates` directory provides templates for the different configuration files.

### Contribution Guidelines

The `CONTRIBUTING.md` file provides detailed guidelines for contributing to the project. It includes information on how to report bugs, suggest features, and submit pull requests.
