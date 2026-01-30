import os
import re

import numpy as np
import matplotlib.pyplot as plt
import pandas as pd

import hamlet.constants as c
from hamlet.analyzer.plotter_base import PlotterBase, decorator_plot_function


class MarketPlotter(PlotterBase):
    def __init__(self, path: dict, config: dict, data_processor):
        super().__init__(path=path, config=config, data_processor=data_processor, name_subdirectory='markets')

    @decorator_plot_function
    def plot_total_balancing(self, **kwargs):
        """
        Generate bar plots for total balancing data across all scenarios and markets.

        Description:
            For each scenario and its associated markets, this method creates stacked bar plots
            to visualize the cost and revenue data for each transaction type. Each market's
            data is plotted on a separate subplot.

        Returns:
            dict: A dictionary where keys are scenario names, and values are matplotlib Figure objects.
                  Each figure contains the plots for all markets in the scenario.
        """
        total_balancing = super().get_plotting_data(data_name='total_balancing')
        result_figs = {}

        # Iterate through all scenarios
        for scenario_name, scenario_data in total_balancing.items():
            market_count = len(scenario_data)
            fig, axes = plt.subplots(
                nrows=market_count,
                ncols=1,
                figsize=(8, 6 * market_count),
                layout="constrained"
            )

            # Ensure axes is iterable, even if there is only one market
            axes = axes if market_count > 1 else [axes]

            # Plot data for each market
            for ax, (market_name, balancing_df) in zip(axes, scenario_data.items()):
                # Plot stacked bar chart for cost and revenue
                balancing_df.plot.bar(ax=ax, width=0.8, stacked=True, label=balancing_df.columns)

                # Plot total balancing as a dotted line
                total_balancing_sum = balancing_df.sum(axis=1)
                total_balancing_sum.plot(ax=ax, style='.', label='Total', color='black')

                # Annotate the total values above each bar
                for idx, value in enumerate(total_balancing_sum):
                    ax.annotate(
                        "{:.2f}".format(value),
                        (idx, value),
                        textcoords="offset points",
                        xytext=(0, 7),  # Offset annotation above the bar
                        ha='center'
                    )

                # Set labels, title, and grid
                ax.set(
                    xlabel='Transaction Type',
                    ylabel='Cost / Revenue [€]',
                    title=market_name.replace(self.path[scenario_name] + '/', '')
                )
                ax.legend(loc='lower left', ncol=1)
                ax.set_axisbelow(True)
                ax.yaxis.grid(True, linestyle='--', which='major')

            # Adjust layout and store the figure
            fig.tight_layout()
            plt.show()
            result_figs[scenario_name] = fig

        return result_figs

    @decorator_plot_function
    def plot_agent_balancing(self, **kwargs):
        """
        Plot agent balancing data for all scenarios.

        Description:
            Generates stacked bar charts for cost and revenue for each agent in all scenarios, with a dot plot overlay
            for total balancing.

        Args:
            **kwargs: Additional arguments to customize the plot.

        Returns:
            dict: A dictionary where keys are scenario names and values are matplotlib Figure objects.
        """

        agent_balancing_data = super().get_plotting_data(data_name='agent_balancing')

        num_scenarios = len(agent_balancing_data)
        fig, axes = plt.subplots(
            nrows=num_scenarios,
            ncols=1,
            figsize=(8, 6 * num_scenarios),
            layout="constrained"
        )

        # Ensure axes is iterable even for a single subplot
        axes = axes if num_scenarios > 1 else [axes]

        for ax, (scenario_name, balancing_df) in zip(axes, agent_balancing_data.items()):
            # Compute total balancing and scale values
            balancing_df['total_balancing'] = balancing_df[c.TC_PRICE_OUT] - balancing_df[c.TC_PRICE_IN]
            stacked_balancing = balancing_df['total_balancing'].unstack(level=c.TC_TYPE_TRANSACTION) / 1e7

            # Plot stacked bar chart for cost and revenue
            stacked_balancing.plot.bar(ax=ax, width=0.8, stacked=True)

            # Plot total balancing as a dotted line
            total_balancing_sum = stacked_balancing.sum(axis=1)
            total_balancing_sum.plot(ax=ax, style='.', label='Total', color='black')

            # Annotate total values above bars
            for idx, value in enumerate(total_balancing_sum):
                ax.annotate(
                    "{:.2f}".format(value),
                    (idx, value),
                    textcoords="offset points",
                    xytext=(0, 7),
                    ha='center'
                )

            # Set labels, title, grid, and rotate x-axis labels
            ax.set(
                xlabel='Agent ID',
                ylabel='Cost / Revenue [€]',
                title=scenario_name
            )
            ax.legend(loc='best')
            ax.yaxis.grid(True, linestyle='--', which='major')
            ax.set_xticklabels(ax.get_xticklabels(), rotation=90, ha='center')

        # Adjust layout and show the figure
        fig.tight_layout()
        plt.show()

        return fig

    @decorator_plot_function
    def plot_average_balancing(self, market_only=False, **kwargs):
        """
        Plot average balancing data for all scenarios. Generates line plots of average pricing data for each market
        across scenarios. Optionally filters for market-only data.

        Args:
            market_only (bool): If True, only include market data in the plot.
            **kwargs: Additional arguments to customize the plot.

        Returns:
            matplotlib.figure.Figure: A figure containing the plots for all scenarios.
        """
        average_pricing_data = super().get_plotting_data(data_name='average_pricing')
        num_scenarios = len(average_pricing_data)

        fig, axes = plt.subplots(
            nrows=num_scenarios,
            ncols=1,
            figsize=(8, 6 * num_scenarios),
            layout="constrained"
        )

        # Ensure axes is iterable even for a single subplot
        axes = axes if num_scenarios > 1 else [axes]

        for ax, (scenario_name, scenario_data) in zip(axes, average_pricing_data.items()):
            market_transactions_list = []

            # Aggregate data for each market in the scenario
            for market_name, market_transactions in scenario_data.items():
                market_transactions = market_transactions.unstack(level=c.TC_TYPE_TRANSACTION)

                # Filter for market-only data if specified
                if market_only:
                    market_transactions = market_transactions[c.TT_MARKET]

                # Sum transactions and prepare for plotting
                market_transactions = market_transactions.sum(axis=1)
                market_transactions.rename(market_name.replace(self.path[scenario_name] + '/', ''), inplace=True)
                market_transactions_list.append(market_transactions)

            # Combine data from all markets
            aggregated_transactions = pd.concat(market_transactions_list, axis=1)

            # Plot aggregated data
            aggregated_transactions.plot(ax=ax)

            # Set labels, title, and grid
            ax.set(
                xlabel='Timesteps',
                ylabel='Average price [€/kWh]',
                title=scenario_name
            )
            ax.legend(loc='lower left', ncol=1)
            ax.yaxis.grid(True, linestyle='--', which='major')

        # Adjust layout and show the figure
        fig.tight_layout()
        plt.show()

        return fig

    @decorator_plot_function
    def plot_weighted_prices_paper(
            self,
            savepath: str = "figures/market_prices.pdf",
            dpi: int = 300,
            price_mode: str = "net_direction",
            market_name: str = "intraday",
            show_points: bool = False,
            seed: int = 1,
            **kwargs,
    ):
        """
        One market -> TWO figures (buy + sell), each containing ALL designs on x-axis.

        Assumes `super().get_plotting_data("weighted_pricing")` returns a dict like:
          {scenario_name: {market_key: df}}

        IMPORTANT: This function does NOT modify / bypass total_balancing.
        It only *reads* it and aggregates across scenarios contained in it.

        Units:
          - Prices in EUR/MWh: multiply by c.EURe7_TO_EUR / c.WH_TO_MWH
          - Energy in MWh: multiply by c.WH_TO_MWH
        """
        import os
        import re
        import numpy as np
        import pandas as pd
        import matplotlib.pyplot as plt

        total_balancing = super().get_plotting_data(data_name="weighted_pricing")
        result_figs = {}

        fontsize = kwargs.get("fontsize", 10)
        figsize = kwargs.get("figsize", (11, 4))
        ylim_buy = kwargs.get("ylim_buy", None)
        ylim_sell = kwargs.get("ylim_sell", None)
        bar_alpha = kwargs.get("bar_alpha", 0.18)
        box_width = kwargs.get("box_width", 0.55)
        bar_width = kwargs.get("bar_width", 0.65)

        rng = np.random.default_rng(seed)

        PRICE_SCALE = c.EURe7_TO_EUR / c.WH_TO_MWH  # EURe7/Wh -> EUR/MWh
        ENERGY_SCALE = c.WH_TO_MWH  # Wh -> MWh

        def _design_from_scenario_key(s: str) -> str:
            # robust: find first "<digits>_" anywhere in the scenario key
            m = re.search(r"(\d+)_", str(s))
            return m.group(1) if m else str(s)

        def _pick_market_df(per_market: dict, wanted: str):
            # keys can be "intraday", "Intraday", "electricity/intraday", "electricity/Intraday", etc.
            wanted_l = wanted.strip().lower()

            # exact (case-insensitive)
            for k, v in per_market.items():
                if str(k).strip().lower() == wanted_l:
                    return k, v

            # suffix match
            matches = []
            for k, v in per_market.items():
                kl = str(k).strip().lower()
                if kl.endswith("/" + wanted_l) or kl.endswith(wanted_l) or wanted_l in kl:
                    matches.append((k, v))
            if len(matches) == 1:
                return matches[0]

            return None, None

        def _collect_long_for_market(wanted_market: str) -> pd.DataFrame:
            rows = []
            for scenario_name, per_market in total_balancing.items():
                if not isinstance(per_market, dict):
                    continue

                k_used, df = _pick_market_df(per_market, wanted_market)
                if df is None or len(df) == 0:
                    continue

                d = df.copy()
                if "price_mode" in d.columns:
                    d = d[d["price_mode"] == price_mode].copy()
                if d.empty:
                    continue

                d["q_net"] = pd.to_numeric(d["q_net"], errors="coerce")
                d["energy_price"] = pd.to_numeric(d["energy_price"], errors="coerce")
                d["total_price"] = pd.to_numeric(d["total_price"], errors="coerce")

                d = d.dropna(subset=[c.TC_ID_AGENT, "side", "q_net", "energy_price", "total_price"])
                d = d[d["q_net"] > 0]
                if d.empty:
                    continue

                d["design"] = _design_from_scenario_key(scenario_name)
                d["market_key"] = str(k_used)

                rows.append(d[[c.TC_TIMESTEP, c.TC_ID_AGENT, "side", "q_net", "energy_price", "total_price", "design"]])

            if not rows:
                return pd.DataFrame()

            return pd.concat(rows, ignore_index=True)

        def _per_agent_reduce(df_long: pd.DataFrame) -> pd.DataFrame:
            # Convert units first
            df_long = df_long.copy()
            df_long["q_net_mwh"] = df_long["q_net"] * ENERGY_SCALE
            df_long["energy_price_eur_mwh"] = df_long["energy_price"] * PRICE_SCALE
            df_long["total_price_eur_mwh"] = df_long["total_price"] * PRICE_SCALE

            # Per (design, side, agent): weighted mean over timesteps with weights q_net_mwh
            gcols = ["design", "side", c.TC_ID_AGENT]
            out = (
                df_long.groupby(gcols, dropna=False)
                .apply(
                    lambda x: pd.Series(
                        dict(
                            agent_total_price=np.average(
                                x["total_price_eur_mwh"].to_numpy(),
                                weights=x["q_net_mwh"].to_numpy(),
                            ),
                            agent_energy_price=np.average(
                                x["energy_price_eur_mwh"].to_numpy(),
                                weights=x["q_net_mwh"].to_numpy(),
                            ),
                            agent_q_mwh=x["q_net_mwh"].sum(),
                        )
                    )
                )
                .reset_index()
            )
            return out

        def _design_stats(per_agent: pd.DataFrame) -> pd.DataFrame:
            stats = (
                per_agent.groupby(["design", "side"], dropna=False)
                .apply(
                    lambda x: pd.Series(
                        dict(
                            mean_total=np.average(
                                x["agent_total_price"].to_numpy(),
                                weights=x["agent_q_mwh"].to_numpy(),
                            ),
                            mean_energy=np.average(
                                x["agent_energy_price"].to_numpy(),
                                weights=x["agent_q_mwh"].to_numpy(),
                            ),
                            sum_q_mwh=x["agent_q_mwh"].sum(),
                        )
                    )
                )
                .reset_index()
            )
            return stats

        def _plot_one_side(per_agent: pd.DataFrame, stats: pd.DataFrame, designs: list[str], side: str,
                           title: str, savepath_side: str, ylim_side):
            fig, ax = plt.subplots(figsize=figsize, constrained_layout=True)
            ax2 = ax.twinx()

            x = np.arange(len(designs))

            # 1) Bars (energy) - always behind
            sum_q = stats.loc[stats["side"] == side, ["design", "sum_q_mwh"]].set_index("design")["sum_q_mwh"]
            bar_vals = np.array([float(sum_q.get(d, 0.0)) for d in designs], dtype=float)

            bars = ax2.bar(
                x,
                bar_vals,
                width=bar_width,
                alpha=bar_alpha,
                zorder=0,
            )
            ax2.set_ylabel("total net energy (MWh)", fontsize=fontsize)
            ax2.tick_params(axis="y", labelsize=fontsize)

            # 2) Boxplot (total price) - always in front
            sub = per_agent[per_agent["side"] == side].copy()
            data = [sub.loc[sub["design"] == d, "agent_total_price"].dropna().to_numpy() for d in designs]

            bp = ax.boxplot(
                data,
                positions=x,
                widths=box_width,
                patch_artist=True,
                showfliers=False,
                medianprops={"color": "black", "linewidth": 1.6},
                boxprops={"facecolor": "lightgray", "edgecolor": "black", "linewidth": 1.2},
                whiskerprops={"color": "black", "linewidth": 1.2},
                capprops={"color": "black", "linewidth": 1.2},
            )

            # Enforce zorder for all boxplot artists (robust across mpl versions)
            for k in ("boxes", "medians", "whiskers", "caps"):
                for artist in bp.get(k, []):
                    artist.set_zorder(3)

            # 3) Optional jitter points, neutral color (no per-design colors)
            if show_points:
                for i, dname in enumerate(designs):
                    y = sub.loc[sub["design"] == dname, "agent_total_price"].dropna().to_numpy()
                    if y.size == 0:
                        continue
                    jitter = rng.uniform(-0.15, 0.15, size=y.size)
                    ax.scatter(
                        np.full_like(y, x[i], dtype=float) + jitter,
                        y,
                        s=8,
                        color="black",
                        alpha=0.35,
                        linewidths=0,
                        zorder=4,
                    )

            # 4) Mean markers + label (keep on top)
            ssub = stats[stats["side"] == side].set_index("design")
            for i, dname in enumerate(designs):
                if dname not in ssub.index:
                    continue
                mean_total = float(ssub.loc[dname, "mean_total"])
                mean_energy = float(ssub.loc[dname, "mean_energy"])
                ax.scatter([x[i]], [mean_total], marker="D", s=55, color="black", zorder=5)
                ax.text(
                    x[i] + 0.05,
                    mean_total,
                    f"E:{mean_energy:.1f}",
                    va="bottom",
                    ha="left",
                    fontsize=fontsize,
                    zorder=6,
                )

            ax.set_title(title, fontsize=fontsize + 1)
            ax.set_ylabel(f"{side} total price (EUR/MWh)", fontsize=fontsize)
            ax.set_xticks(x)
            ax.set_xticklabels(designs, fontsize=fontsize)
            ax.tick_params(axis="y", labelsize=fontsize)
            ax.grid(True, axis="y", alpha=0.25, zorder=1)

            if ylim_side is not None:
                ax.set_ylim(ylim_side)

            os.makedirs(os.path.dirname(savepath_side), exist_ok=True)
            fig.savefig(savepath_side, dpi=dpi, bbox_inches="tight")
            return fig

        # ---- run for exactly this market_name ----
        df_long = _collect_long_for_market(market_name)
        if df_long.empty:
            raise ValueError(
                f"No data found for market_name={market_name!r}. "
                f"Check available market keys in total_balancing."
            )

        per_agent = _per_agent_reduce(df_long)
        stats = _design_stats(per_agent)

        designs = sorted(
            per_agent["design"].dropna().unique().tolist(),
            key=lambda x: int(x) if str(x).isdigit() else str(x),
        )

        base, ext = os.path.splitext(savepath)

        if "buy" in per_agent["side"].unique():
            sp = f"{base}_{market_name}_buy{ext}"
            result_figs[f"{market_name}_buy"] = _plot_one_side(
                per_agent=per_agent,
                stats=stats,
                designs=designs,
                side="buy",
                title=f"{market_name} - buy prices ({price_mode})",
                savepath_side=sp,
                ylim_side=ylim_buy,
            )

        if "sell" in per_agent["side"].unique():
            sp = f"{base}_{market_name}_sell{ext}"
            result_figs[f"{market_name}_sell"] = _plot_one_side(
                per_agent=per_agent,
                stats=stats,
                designs=designs,
                side="sell",
                title=f"{market_name} - sell prices ({price_mode})",
                savepath_side=sp,
                ylim_side=ylim_sell,
            )

        return result_figs

    @decorator_plot_function
    def plot_welfare_paper(self, savepath: str = "figures/welfare.pdf", dpi: int = 300, **kwargs):
        """
        Plot welfare metrics for different market types as per the paper's requirements.

        Args:
            savepath (str): Path to save the generated figure.
            dpi (int): Dots per inch for the saved figure.
            **kwargs: Additional arguments to customize the plot.
        Returns:
            matplotlib.figure.Figure: A figure containing the welfare plots.
        """

        total_balancing = super().get_plotting_data(data_name='total_balancing')
        result_figs = {}

        return result_figs

    @decorator_plot_function
    def plot_equity_index_paper(self, savepath: str = "figures/equity_index.pdf", dpi: int = 300, **kwargs):
        """
        Plot equity index metrics for different market types as per the paper's requirements.

        Args:
            savepath (str): Path to save the generated figure.
            dpi (int): Dots per inch for the saved figure.
            **kwargs: Additional arguments to customize the plot.
        Returns:
            matplotlib.figure.Figure: A figure containing the equity index plots.
        """

        total_balancing = super().get_plotting_data(data_name='total_balancing')
        result_figs = {}

        return result_figs

    @decorator_plot_function
    def plot_cross_subsidy_paper(self, savepath: str = "figures/cross_subsidy.pdf", dpi: int = 300, **kwargs):
        """
        Plot cross-subsidy metrics for different market types as per the paper's requirements.

        Args:
            savepath (str): Path to save the generated figure.
            dpi (int): Dots per inch for the saved figure.
            **kwargs: Additional arguments to customize the plot.
        Returns:
            matplotlib.figure.Figure: A figure containing the cross-subsidy plots.
        """

        total_balancing = super().get_plotting_data(data_name='total_balancing')
        result_figs = {}

        return result_figs