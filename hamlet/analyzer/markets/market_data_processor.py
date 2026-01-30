import os
import pandas as pd
import numpy as np
import hamlet.functions as f
import hamlet.constants as c
from hamlet.analyzer.data_processor_base import DataProcessorBase


class MarketDataProcessor(DataProcessorBase):
    def __init__(self, path: dict, config: dict):
        super().__init__(path=path, config=config, name_subdirectory='markets')

    def process_total_balancing(self):
        """
        Compute total balancing data over time for all scenarios.

        Returns:
            dict: A dictionary where keys are scenario names and values are the total balancing data for each scenario,
            represented as DataFrames.
        """
        results_summary = {}

        for scenario_name, results_path in self.path.items():
            scenario_data = self._get_market_transactions_for_scenario(path=results_path, scenario_data={})
            for market_name, market_transactions in scenario_data.items():
                # Extract unique transaction types
                transaction_types = market_transactions[c.TC_TYPE_TRANSACTION].unique().tolist()
                result_df = pd.DataFrame(index=transaction_types, columns=['cost', 'revenue'])

                # Compute cost and revenue for each transaction type
                for transaction_type in transaction_types:
                    transactions_of_type = market_transactions[market_transactions[c.TC_TYPE_TRANSACTION] ==
                                                               transaction_type]
                    revenue = transactions_of_type[c.TC_PRICE_OUT].sum().item()
                    cost = transactions_of_type[c.TC_PRICE_IN].sum().item()
                    result_df.loc[transaction_type, 'cost'] = -cost
                    result_df.loc[transaction_type, 'revenue'] = revenue

                # Scale results for easier interpretation
                result_df /= 1e7
                scenario_data[market_name] = result_df

            results_summary[scenario_name] = scenario_data

        return results_summary

    def process_agent_balancing(self):
        """
        Compute total balancing data for each agent for all scenarios.

        Returns:
            dict: A dictionary where keys are scenario names and values are the total balancing data for each agent for
            each scenario, represented as DataFrames.
        """
        results_summary = {}

        for scenario_name, results_path in self.path.items():   # iterate all scenarios
            agent_balancing = None
            scenario_data = self._get_market_transactions_for_scenario(path=results_path, scenario_data={})
            for market_name, market_transactions in scenario_data.items():  # iterate all markets
                # adjust market transactions and get balancing for each agent
                if agent_balancing is None:
                    agent_balancing = market_transactions[[c.TC_TYPE_TRANSACTION, c.TC_PRICE_IN, c.TC_PRICE_OUT,
                                                           c.TC_ID_AGENT]].groupby(by=[c.TC_ID_AGENT,
                                                                                       c.TC_TYPE_TRANSACTION]).sum()
                else:
                    agent_balancing += market_transactions[[c.TC_TYPE_TRANSACTION, c.TC_PRICE_IN, c.TC_PRICE_OUT,
                                                            c.TC_ID_AGENT]].groupby(by=[c.TC_ID_AGENT,
                                                                                        c.TC_TYPE_TRANSACTION]).sum()

            results_summary[scenario_name] = agent_balancing

        return results_summary

    def process_average_pricing(self):
        """
        Process average pricing data for all scenarios.

        Description:
            Calculates the average price per transaction type for each market across all scenarios.
            Results are scaled for easier interpretation.

        Returns:
            dict: A dictionary where keys are scenario names and values are dictionaries of average
                  pricing data per market.
        """
        results_summary = {}

        for scenario_name, results_path in self.path.items():
            # Retrieve market transactions for the scenario
            scenario_data = self._get_market_transactions_for_scenario(path=results_path, scenario_data={})

            for market_name, market_transactions in scenario_data.items():
                # Group data by timestep and transaction type, and calculate sums
                market_transactions = market_transactions[[
                    c.TC_TIMESTEP, c.TC_TYPE_TRANSACTION, c.TC_PRICE_IN, c.TC_ENERGY_IN
                ]].groupby(by=[c.TC_TIMESTEP, c.TC_TYPE_TRANSACTION]).sum()

                # Calculate average price and scale for easier interpretation
                market_transactions['average_price'] = (
                                                               market_transactions[c.TC_PRICE_IN] / market_transactions[
                                                           c.TC_ENERGY_IN]
                                                       ) / 1e5

                # Retain only the average price column
                scenario_data[market_name] = market_transactions['average_price']

            # Store processed data for the scenario
            results_summary[scenario_name] = scenario_data

        return results_summary

    def process_weighted_pricing(self, price_mode: str = "net_direction"):
        """
        Build per-agent, per-timestep total buy/sell prices:
          total_price = energy_price(mode) + (grid_fee + levies) / abs(net_energy)

        price_mode:
          - "all_transactions": energy_price from all transactions (signed average, churn-sensitive)
          - "net_direction": energy_price from only the net direction (buy-only or sell-only)
          - "favorable": energy_price from the most favorable transaction closest to the timestep

        Returns
        -------
        results_summary : dict
            results_summary[scenario_name][market_name] = pd.DataFrame with columns:
              ["timestep","id_agent","side","price_mode","q_net",
               "energy_price","fee_price","total_price"]
        """
        import numpy as np
        import pandas as pd

        results_summary = {}

        FEE_TYPES = {"grid_fee", "levies"}
        BUY, SELL = "buy", "sell"

        for scenario_name, results_path in self.path.items():
            scenario_data = self._get_market_transactions_for_scenario(
                path=results_path, scenario_data={}
            )

            for market_name, df in scenario_data.items():

                # ---- required columns (constants only) ----
                required_cols = {
                    c.TC_TIMESTEP,
                    c.TC_ID_AGENT,
                    c.TC_TYPE_TRANSACTION,
                    c.TC_ENERGY_IN,
                    c.TC_ENERGY_OUT,
                    c.TC_PRICE_IN,
                    c.TC_PRICE_OUT,
                }
                missing = required_cols - set(df.columns)
                if missing:
                    raise ValueError(
                        f"{scenario_name}/{market_name}: missing columns {sorted(missing)}"
                    )

                cols_keep = [
                    c.TC_TIMESTEP,
                    c.TC_ID_AGENT,
                    c.TC_TYPE_TRANSACTION,
                    c.TC_ENERGY_IN,
                    c.TC_ENERGY_OUT,
                    c.TC_PRICE_IN,
                    c.TC_PRICE_OUT,
                ]
                if c.TC_TIMESTAMP in df.columns:
                    cols_keep.append(c.TC_TIMESTAMP)
                if c.TC_PRICE_PU_IN in df.columns:
                    cols_keep.append(c.TC_PRICE_PU_IN)
                if c.TC_PRICE_PU_OUT in df.columns:
                    cols_keep.append(c.TC_PRICE_PU_OUT)

                d = df[cols_keep].copy()

                for col in [
                    c.TC_ENERGY_IN,
                    c.TC_ENERGY_OUT,
                    c.TC_PRICE_IN,
                    c.TC_PRICE_OUT,
                ]:
                    d[col] = pd.to_numeric(d[col], errors="coerce").fillna(0.0)

                # ---- split energy vs fee rows ----
                is_fee = d[c.TC_TYPE_TRANSACTION].isin(FEE_TYPES)
                d_energy = d.loc[~is_fee].copy()
                d_fee = d.loc[is_fee].copy()

                grp = [c.TC_TIMESTEP, c.TC_ID_AGENT]

                # ---- net energy (energy rows only) ----
                net = (
                    d_energy.groupby(grp, dropna=False)
                    .agg(
                        e_in=(c.TC_ENERGY_IN, "sum"),
                        e_out=(c.TC_ENERGY_OUT, "sum"),
                        v_in=(c.TC_PRICE_IN, "sum"),
                        v_out=(c.TC_PRICE_OUT, "sum"),
                    )
                    .reset_index()
                )

                net["net_energy"] = net["e_in"] - net["e_out"]
                net = net.loc[net["net_energy"] != 0].copy()
                net["side"] = np.where(net["net_energy"] > 0, BUY, SELL)
                net["q_net"] = net["net_energy"].abs()

                # ---- fees / levies add-on ----
                fee = (
                    d_fee.groupby(grp, dropna=False)
                    .agg(
                        fee_in=(c.TC_PRICE_IN, "sum"),
                        fee_out=(c.TC_PRICE_OUT, "sum"),
                    )
                    .reset_index()
                )
                fee["fee_value"] = fee["fee_in"] - fee["fee_out"]

                net = net.merge(
                    fee[[c.TC_TIMESTEP, c.TC_ID_AGENT, "fee_value"]],
                    on=grp,
                    how="left",
                    validate="1:1",
                )
                net["fee_value"] = net["fee_value"].fillna(0.0)
                net["fee_price"] = net["fee_value"] / net["q_net"]

                # ---- energy price modes ----
                if price_mode == "all_transactions":
                    net["energy_price"] = (net["v_in"] - net["v_out"]) / net["net_energy"]
                    net["energy_price"] = net["energy_price"].abs()

                elif price_mode == "net_direction":
                    buy_price = net["v_in"] / net["e_in"].replace(0, np.nan)
                    sell_price = net["v_out"] / net["e_out"].replace(0, np.nan)

                    net["energy_price"] = pd.Series(
                        np.where(net["side"] == BUY, buy_price, sell_price),
                        index=net.index,
                    ).fillna(0.0)

                elif price_mode == "favorable":
                    if c.TC_TIMESTAMP not in d_energy.columns:
                        buy_price = net["v_in"] / net["e_in"].replace(0, np.nan)
                        sell_price = net["v_out"] / net["e_out"].replace(0, np.nan)
                        net["energy_price"] = pd.Series(np.where(
                            net["side"] == BUY, buy_price, sell_price
                        ), index=net.index).fillna(0.0)
                    else:
                        te = d_energy[
                            [
                                c.TC_TIMESTEP,
                                c.TC_TIMESTAMP,
                                c.TC_ID_AGENT,
                                c.TC_ENERGY_IN,
                                c.TC_ENERGY_OUT,
                            ]
                        ].copy()

                        te["is_buy_tx"] = te[c.TC_ENERGY_IN] > 0
                        te["is_sell_tx"] = te[c.TC_ENERGY_OUT] > 0

                        te["ppu_buy"] = (
                            d_energy[c.TC_PRICE_PU_IN]
                            if c.TC_PRICE_PU_IN in d_energy.columns
                            else np.nan
                        )
                        te["ppu_sell"] = (
                            d_energy[c.TC_PRICE_PU_OUT]
                            if c.TC_PRICE_PU_OUT in d_energy.columns
                            else np.nan
                        )

                        te[c.TC_TIMESTAMP] = pd.to_datetime(
                            te[c.TC_TIMESTAMP], utc=True, errors="coerce"
                        )
                        te[c.TC_TIMESTEP] = pd.to_datetime(
                            te[c.TC_TIMESTEP], utc=True, errors="coerce"
                        )
                        te["dt_abs_s"] = (
                                te[c.TC_TIMESTAMP] - te[c.TC_TIMESTEP]
                        ).abs().dt.total_seconds()

                        buy = te.loc[te["is_buy_tx"] & te["ppu_buy"].notna(), [c.TC_TIMESTEP, c.TC_ID_AGENT, "dt_abs_s",
                                                                               "ppu_buy"]]
                        sell = te.loc[
                            te["is_sell_tx"] & te["ppu_sell"].notna(), [c.TC_TIMESTEP, c.TC_ID_AGENT, "dt_abs_s",
                                                                        "ppu_sell"]]

                        if not buy.empty:
                            buy_min_dt = buy.groupby(grp, dropna=False)["dt_abs_s"].min().rename("min_dt").reset_index()
                            buy = buy.merge(buy_min_dt, on=grp, how="inner")
                            buy = buy.loc[buy["dt_abs_s"] == buy["min_dt"]]
                            buy_best = buy.groupby(grp, dropna=False)["ppu_buy"].min().rename("best_buy").reset_index()
                        else:
                            buy_best = pd.DataFrame(columns=grp + ["best_buy"])

                        if not sell.empty:
                            sell_min_dt = sell.groupby(grp, dropna=False)["dt_abs_s"].min().rename(
                                "min_dt").reset_index()
                            sell = sell.merge(sell_min_dt, on=grp, how="inner")
                            sell = sell.loc[sell["dt_abs_s"] == sell["min_dt"]]
                            sell_best = sell.groupby(grp, dropna=False)["ppu_sell"].max().rename(
                                "best_sell").reset_index()
                        else:
                            sell_best = pd.DataFrame(columns=grp + ["best_sell"])

                        net = net.merge(buy_best, on=grp, how="left", validate="1:1")
                        net = net.merge(sell_best, on=grp, how="left", validate="1:1")

                        fallback_buy = net["v_in"] / net["e_in"].replace(0, np.nan)
                        fallback_sell = net["v_out"] / net["e_out"].replace(0, np.nan)

                        net["energy_price"] = pd.Series(
                            np.where(
                                net["side"] == BUY,
                                net["best_buy"].fillna(fallback_buy),
                                net["best_sell"].fillna(fallback_sell),
                            ),
                            index=net.index,
                        ).fillna(0.0)

                        net = net.drop(columns=["best_buy", "best_sell"], errors="ignore")

                else:
                    raise ValueError(
                        "price_mode must be one of: "
                        "'all_transactions', 'net_direction', 'favorable'"
                    )

                # ---- total price ----
                net["total_price"] = net["energy_price"] + net["fee_price"]
                net["price_mode"] = price_mode

                scenario_data[market_name] = net[
                    [
                        c.TC_TIMESTEP,
                        c.TC_ID_AGENT,
                        "side",
                        "price_mode",
                        "q_net",
                        "energy_price",
                        "fee_price",
                        "total_price",
                    ]
                ]

            results_summary[scenario_name] = scenario_data

        return results_summary

    def _get_market_transactions_for_scenario(self, path, scenario_data):
        """
        Recursively read market transactions data for a given scenario.

        Args:
            path (str): The file path of the current directory.
            scenario_data (dict): Dictionary to store computed results for the scenario.

        Returns:
            dict: Updated `scenario_data` with market transactions data for the scenario.
        """
        # Recursively traverse subdirectories
        subdirectories = f.get_all_subdirectories(path)

        if subdirectories:
            for sub_directory in subdirectories:
                scenario_data = self._get_market_transactions_for_scenario(os.path.join(path, sub_directory),
                                                                           scenario_data)

        # Process market transactions if available
        if 'market_transactions.ft' in os.listdir(path):
            market_transactions = pd.read_feather(os.path.join(path, 'market_transactions.ft'))

            # Filter out retailer transactions
            market_transactions = market_transactions[market_transactions[c.TC_ID_AGENT] != 'retailer']

            scenario_data[path] = market_transactions

        return scenario_data
