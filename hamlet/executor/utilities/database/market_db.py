__author__ = "jiahechu"
__credits__ = ""
__license__ = ""
__maintainer__ = "jiahechu"
__email__ = "jiahe.chu@tum.de"

import datetime
import os
import shutil

import polars as pl

from hamlet import constants as c
from hamlet import functions as f


class MarketDB:
    """Database contains all the information for markets.
    Should only be connected with Database class, no connection with main Executor."""

    def __init__(self, market_type, name, market_path, retailer_path):
        self.market_type = market_type
        self.market_name = name
        self.market_path = market_path
        self.market_config = f.load_file(path=os.path.join(market_path, 'config.json'))
        self.market_save = None  # path to save the market
        self.retailer_path = retailer_path
        self.market_transactions = pl.DataFrame()
        self.bids_cleared = pl.DataFrame()
        self.bids_uncleared = pl.DataFrame()
        self.offers_cleared = pl.DataFrame()
        self.offers_uncleared = pl.DataFrame()
        self.positions_matched = pl.DataFrame()
        self.retailer = pl.DataFrame()

        self._net_cache = {} # cache for net energy (as it otherwise blows up) dict[timestamp -> dict[agent_id -> int]]

        # Tuples of (file name, file schema)
        self.files = [(f'{c.TN_MARKET_TRANSACTIONS}.ft', c.TS_MARKET_TRANSACTIONS),
                      (f'{c.TN_BIDS_CLEARED}.ft', c.TS_BIDS_CLEARED),
                      (f'{c.TN_BIDS_UNCLEARED}.ft', c.TS_BIDS_UNCLEARED),
                      (f'{c.TN_OFFERS_CLEARED}.ft', c.TS_OFFERS_CLEARED),
                      (f'{c.TN_OFFERS_UNCLEARED}.ft', c.TS_OFFERS_UNCLEARED)]

    def register_market(self):
        """Assign class attribute from data in market folder."""
        self.retailer = f.load_file(path=os.path.join(self.retailer_path, 'retailer.ft'), df='polars', method='eager')
        self.market_transactions = pl.DataFrame(schema=c.TS_MARKET_TRANSACTIONS)
        self.bids_cleared = pl.DataFrame(schema=c.TS_BIDS_CLEARED)
        self.bids_uncleared = pl.DataFrame(schema=c.TS_BIDS_UNCLEARED)
        self.offers_cleared = pl.DataFrame(schema=c.TS_OFFERS_CLEARED)
        self.offers_uncleared = pl.DataFrame(schema=c.TS_OFFERS_UNCLEARED)
        self.positions_matched = pl.DataFrame(schema=c.TS_POSITIONS_MATCHED)

    def load_market_from_files(self, market_transactions_only=True):
        """Load market market data from files"""
        self.retailer = f.load_file(path=os.path.join(self.retailer_path, f'retailer.ft'), df='polars', method='eager')
        for file_name, schema in self.files:
            # Skip other files except market transactions
            if market_transactions_only and not file_name.startswith(c.TN_MARKET_TRANSACTIONS):
                continue
            if os.path.exists(os.path.join(self.market_path, file_name)):
                # load file
                df: pl.DataFrame = f.load_file(path=os.path.join(self.market_path, file_name), df='polars',
                                               method='eager', parse_dates=True)
                # cast dataframe to the given schema
                df = df.cast(schema)
                # get database name
                attr_name = file_name.rsplit('.', 1)[0]
                # update class attribute with dataframe
                setattr(self, attr_name, df)

    def save_market(self, path, save_all: bool = False):
        """Save market data to given path."""

        # Update market path
        self.market_save = os.path.abspath(path)

        f.save_file(path=os.path.join(path, 'market_transactions.ft'), data=self.market_transactions, df='polars')
        # TODO: put back in when the data is available. If there is no use for the table, remove it and create it
        #  in the analyzer
        # f.save_file(path=os.path.join(path, 'positions_matched.csv'), data=self.positions_matched
        #             , df='polars')
        f.save_file(path=os.path.join(path, 'retailer.ft'), data=self.retailer, df='polars')

        # Data is not saved if save_all is False
        if save_all:
            f.save_file(path=os.path.join(path, 'bids_cleared.ft'), data=self.bids_cleared, df='polars')
            f.save_file(path=os.path.join(path, 'bids_uncleared.ft'), data=self.bids_uncleared, df='polars')
            f.save_file(path=os.path.join(path, 'offers_cleared.ft'), data=self.offers_cleared, df='polars')
            f.save_file(path=os.path.join(path, 'offers_uncleared.ft'), data=self.offers_uncleared, df='polars')

    def save_and_drop_past_records_old(self, timestamp, path_results):
        """Save market data out of horizon to files and drop the past records."""
        horizon_range = self.market_config['clearing']['timing']['horizon'][1]
        start_horizon_ts = timestamp - datetime.timedelta(seconds=horizon_range)

        for file_name, schema in self.files:
            attr_name, extension = file_name.rsplit('.', 1)
            path = os.path.join(path_results, 'markets', self.market_type, self.market_name, 'past_data', attr_name)
            # Create new folder if nonexisting
            f.create_folder(path, delete=False)
            # Skip saving data if all data is within horizon
            df = getattr(self, attr_name)
            min_timestep = df.select(pl.min(c.TC_TIMESTEP)).item()
            if min_timestep and min_timestep >= start_horizon_ts:
                continue
            past_data = df.filter(pl.col(c.TC_TIMESTEP) < start_horizon_ts)
            # Save dataframe to file if nonempty
            if len(past_data):
                f.save_file(path=os.path.join(path, f'{attr_name}_{start_horizon_ts.timestamp()}.{extension}'),
                            data=past_data, df='polars')
            # Replace with new data
            new_data = df.filter(pl.col(c.TC_TIMESTEP) >= start_horizon_ts)
            setattr(self, attr_name, new_data)

    def save_and_drop_past_records(self, timestamp, path_results):
        """Save market data out of horizon to files and drop the past records.

        Optimized to avoid full scans and duplicate filters on large DataFrames.
        Assumes TC_TIMESTEP is monotonically increasing (append-only time series),
        which holds for normal operation. Falls back gracefully when needed.
        """
        horizon_range = self.market_config['clearing']['timing']['horizon'][1]
        start_horizon_ts = timestamp - datetime.timedelta(seconds=horizon_range)

        for file_name, schema in self.files:
            attr_name, extension = file_name.rsplit('.', 1)
            df: pl.DataFrame = getattr(self, attr_name)

            # Fast exits for empty frames
            if df.is_empty():
                continue

            # Get the time column once
            ts_col = df.get_column(c.TC_TIMESTEP)

            # If data already within horizon (minimum ts >= start), skip entirely.
            # For sorted frames, the first element is the minimum.
            try:
                # Prefer O(1) first element if sorted; otherwise compute min.
                is_sorted = getattr(ts_col, "is_sorted", lambda: False)()
            except Exception:
                is_sorted = False

            if is_sorted:
                min_timestep = ts_col[0]
            else:
                # Fallback: one-pass aggregation for min
                min_timestep = df.select(pl.min(c.TC_TIMESTEP)).item()

            if min_timestep is not None and min_timestep >= start_horizon_ts:
                continue

            # Determine split index (number of rows that are strictly before horizon start)
            split_idx = None
            if is_sorted and hasattr(ts_col, "search_sorted"):
                try:
                    # search_sorted gives the left insertion index -> count of values < start_horizon_ts
                    split_idx = int(ts_col.search_sorted(start_horizon_ts, side="left"))
                except Exception:
                    split_idx = None

            if split_idx is None:
                # Fallback: compute count of rows before horizon with a single pass
                split_idx = int(
                    df.select((pl.col(c.TC_TIMESTEP) < start_horizon_ts).sum()).item()
                )

            # If nothing to drop, skip I/O and slicing
            if split_idx <= 0:
                continue

            # Slice instead of filtering twice; O(1) view + potential copy on write
            past_data = df.slice(0, split_idx)
            new_data = df.slice(split_idx)

            # Save dataframe to file if nonempty (defer folder creation until needed)
            if past_data.height > 0:
                path = os.path.join(
                    path_results,
                    'markets', self.market_type, self.market_name,
                    'past_data', attr_name
                )
                f.create_folder(path, delete=False)
                f.save_file(
                    path=os.path.join(path, f'{attr_name}_{start_horizon_ts.timestamp()}.{extension}'),
                    data=past_data,
                    df='polars'
                )

            # Replace with new data in memory
            setattr(self, attr_name, new_data)

    def concat_past_data(self, delete_dir=True):
        """Concatenates past data saved in files"""
        # Files to be processed. Tuples of (file name, file schema)
        for file_name, schema in self.files:
            # Get attribute name
            attr_name = file_name.rsplit('.', 1)[0]
            # Get attribute path
            path = os.path.join(self.market_save, 'past_data', attr_name)
            # Collect dataframe parts
            df_parts = [getattr(self, attr_name)]  # initialize with current data
            # Add all saved data in files
            try:
                for file_part in os.listdir(path):
                    df = f.load_file(path=os.path.join(path, file_part), df='polars', method='eager', parse_dates=True)
                    df = df.cast(schema)
                    df_parts.append(df)
            except FileNotFoundError:
                continue
            # If list is nonempty, concatenate and save dataframe
            if df_parts:
                df = pl.concat(df_parts)
                df = df.sort(by=[c.TC_TIMESTAMP, c.TC_TIMESTEP]).to_pandas()
                f.save_file(path=os.path.join(self.market_save, file_name), data=df, df='pandas')
            # Optionally delete the past data
            if delete_dir:
                shutil.rmtree(path)

    def set_market_transactions(self, data):
        self.market_transactions = data

    def set_bids_cleared(self, data):
        self.bids_cleared = data

    def set_bids_uncleared(self, data):
        self.bids_uncleared = data

    def set_offers_cleared(self, data):
        self.offers_cleared = data

    def set_offers_uncleared(self, data):
        self.offers_uncleared = data

    def set_positions_matched(self, data):
        self.positions_matched = data

    def set_net_cache_for_ts(self, timestamp, mapping: dict):
        self._net_cache[timestamp] = mapping

    def get_net_energy_for_ts(self, timestamp) -> dict:
        return self._net_cache.get(timestamp, dict())

    def get_agent_net_for_ts(self, agent_id, timestamp) -> int:
        cache = self.get_net_energy_for_ts(timestamp)
        return int(cache.get(agent_id, 0)) if cache else 0
