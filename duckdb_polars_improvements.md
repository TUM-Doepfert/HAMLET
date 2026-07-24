# DuckDB and Polars 1.0 Improvements in HAMLET

This document outlines the improvements made to the HAMLET framework by integrating DuckDB for database operations and upgrading to Polars 1.0 for data processing.

## Overview of Changes

The following high-priority improvements have been implemented:

1. **Database Serialization and State Management (DuckDB)**
   - Replaced deepcopy-based database serialization with DuckDB
   - Implemented efficient database snapshots for state management
   - Reduced memory usage during database operations

2. **Market Data Retrieval and Processing (DuckDB)**
   - Implemented DuckDB-based market data retrieval
   - Optimized filtering and joining of market data
   - Reduced memory pressure during data processing

3. **Market Clearing Operations (Polars 1.0)**
   - Updated code to use Polars 1.0 features
   - Replaced try-except blocks with column existence checks
   - Implemented right joins for more efficient data processing

4. **Database Filtering Operations (Polars 1.0)**
   - Simplified filtering logic using Polars 1.0 features
   - Improved handling of datetime objects in filters
   - Reduced code complexity and improved performance

## Technical Details

### Database Serialization and State Management

The original implementation used Python's `deepcopy` to create copies of the database for state management, which was inefficient for large databases. The new implementation uses DuckDB to store serialized objects in tables, with separate tables for agents, markets, grids, and general data.

Key methods added:
- `create_snapshot()`: Creates a snapshot of the database using DuckDB
- `__load_from_snapshot()`: Loads the database state from a DuckDB snapshot
- `cleanup()`: Cleans up temporary files created for snapshots

### Market Data Retrieval and Processing

The original implementation used Polars for filtering and joining market data, which could be inefficient for large datasets. The new implementation uses DuckDB to perform these operations, which is more efficient for analytical queries.

Key changes:
- Replaced the `get_bids_offers` method with a DuckDB-based implementation
- Implemented SQL-based filtering for market data
- Optimized memory usage during data processing

### Market Clearing Operations

The original implementation used try-except blocks to handle cases where columns might not exist in DataFrames. The new implementation uses Polars 1.0 features to check if columns exist before operating on them.

Key changes:
- Replaced try-except blocks with column existence checks
- Updated join operations to use Polars 1.0's right join
- Improved code readability and maintainability

### Database Filtering Operations

The original implementation had complex logic for filtering market data, especially for datetime objects. The new implementation uses Polars 1.0's improved filtering capabilities to simplify this logic.

Key changes:
- Simplified filtering logic using Polars 1.0's `is_in` method
- Improved handling of datetime objects in filters
- Reduced code complexity and improved performance

## Performance Improvements

The implemented changes are expected to result in the following performance improvements:

1. **Reduced Memory Usage**
   - Lower peak memory usage during database operations
   - More efficient memory management for large datasets
   - Reduced memory pressure during result processing

2. **Faster Execution**
   - More efficient database serialization and state management
   - Faster market data retrieval and processing
   - Improved performance for filtering and joining operations

3. **Better Scalability**
   - More efficient handling of large datasets
   - Better performance with increasing number of agents
   - Improved multi-core scaling

## How to Use

The improvements have been implemented in a way that maintains the existing API, so no changes to user code are required. However, to take full advantage of the improvements, make sure you have the following dependencies installed:

```
polars>=1.0.0
duckdb>=0.9.0
```

You can install these dependencies using the provided `requirements.txt` file and the `setup_venv.py` script:

```bash
python setup_venv.py
```

This will create a virtual environment with all the required dependencies installed using the uv package manager.

## Benchmarking

To benchmark the performance improvements, you can use the provided `benchmark_duckdb.py` script:

```bash
python run_benchmarks.py
```

This will run benchmarks for the following operations:
- Database serialization
- Market data retrieval
- Full simulation run

The results will be saved in the `benchmark_results` directory, with comparisons between the original and improved implementations.

## Conclusion

The integration of DuckDB and upgrade to Polars 1.0 has significantly improved the performance and efficiency of the HAMLET framework, particularly for database operations and data processing. These improvements make HAMLET more suitable for large-scale simulations and complex market scenarios.