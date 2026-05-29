import os
import re

import numpy as np
import matplotlib.pyplot as plt
import pandas as pd

import hamlet.constants as c
from hamlet.analyzer.plotter_base import PlotterBase, decorator_plot_function
import seaborn as sns
from matplotlib.lines import Line2D
from matplotlib.patches import Patch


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
            benchmark: pd.DataFrame = None,
            show_points: bool = False,
            seed: int = 1,
            colors: dict | None = None,
            **kwargs,
    ):
        """
        One market -> TWO figures (buy + sell), each containing ALL designs on x-axis.

        Assumes `super().get_plotting_data("weighted_pricing")` returns a dict like:
          {scenario_name: {market_key: df}}

        IMPORTANT: This function does NOT modify / bypass total_balancing.
        It only reads it and aggregates across scenarios contained in it.

        Units:
          - Prices in EUR/MWh: multiply by c.EURe7_TO_EUR / c.WH_TO_MWH
          - Energy in MWh: multiply by c.WH_TO_MWH
        """

        total_balancing = super().get_plotting_data(data_name="weighted_pricing")
        result_figs = {}

        fontsize = kwargs.get("fontsize", 10)
        ylim_buy = kwargs.get("ylim_buy", None)
        ylim_sell = kwargs.get("ylim_sell", None)
        box_width = kwargs.get("box_width", 0.55)

        rng = np.random.default_rng(seed)

        PRICE_SCALE = c.EURe7_TO_EUR / c.WH_TO_MWH
        ENERGY_SCALE = c.WH_TO_MWH

        def _design_from_scenario_key(s: str) -> str:
            m = re.search(r"(\d+)_", str(s))
            return m.group(1) if m else str(s)

        def _pick_market_df(per_market: dict, wanted: str):
            wanted_l = wanted.strip().lower()

            for k, v in per_market.items():
                if str(k).strip().lower() == wanted_l:
                    return k, v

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
            df_long = df_long.copy()
            df_long["q_net_mwh"] = df_long["q_net"] * ENERGY_SCALE
            df_long["energy_price_eur_mwh"] = df_long["energy_price"] * PRICE_SCALE
            df_long["total_price_eur_mwh"] = df_long["total_price"] * PRICE_SCALE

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

            out = out[out['agent_q_mwh'] > 0.01]  #  agent needs to have traded at least 10 kWh to be considered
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

        def _plot_one_side(
                per_agent: pd.DataFrame,
                stats: pd.DataFrame,
                designs: list[str],
                side: str,
                benchmark: pd.DataFrame,
                title: str,
                savepath_side: str,
                ylim_side,
        ):
            from matplotlib.lines import Line2D

            edge = "#2F2F2F"
            whisk = "#6B6B6B"
            grid = "#C9C9C9"
            accent = "#E69F00"
            zebra_a = "#FFFFFF"
            zebra_b = "#FAFAFA"
            header_color = "#F0F0F0"
            fallback_color = "#DCE9F7"

            local_colors = colors or {d: fallback_color for d in designs}

            fig = plt.figure(figsize=kwargs.get("figsize_side", (8.2, 5.6)), layout="constrained")
            gs = fig.add_gridspec(nrows=2, ncols=1, height_ratios=[4.8, 1.4])

            ax = fig.add_subplot(gs[0])
            ax_tbl = fig.add_subplot(gs[1])
            ax_tbl.axis("off")

            x = np.arange(1, len(designs) + 1)

            # Secondary axis: traded energy bars
            ax2 = ax.twinx()

            sum_q = (
                stats.loc[stats["side"] == side, ["design", "sum_q_mwh"]]
                .set_index("design")["sum_q_mwh"]
            )
            bar_vals = np.array([float(sum_q.get(d, 0.0)) for d in designs], dtype=float)

            for xi, dname, val in zip(x, designs, bar_vals):
                ax2.bar(
                    xi,
                    val,
                    width=0.62,
                    color=local_colors.get(dname, fallback_color),
                    edgecolor="none",
                    alpha=0.3,
                    zorder=0,
                )

            ax2.set_ylabel("Total energy (MWh)", fontsize=fontsize)
            ax2.tick_params(axis="y", labelsize=fontsize)
            ax2.grid(False)

            ax.set_zorder(2)
            ax.patch.set_alpha(0)

            # Price boxplot
            sub = per_agent[per_agent["side"] == side].copy()
            data = [sub.loc[sub["design"] == d, "agent_total_price"].dropna().to_numpy() for d in designs]

            box = ax.boxplot(
                data,
                labels=designs,
                patch_artist=True,
                widths=box_width,
                showfliers=False,
                whis=1.5,
                positions=x,
            )

            for i, b in enumerate(box["boxes"]):
                dname = designs[i]
                b.set(
                    facecolor=local_colors.get(dname, fallback_color),
                    edgecolor=edge,
                    linewidth=1.0,
                    alpha=0.7,
                )

            for m in box["medians"]:
                m.set(color=edge, linewidth=1.6)
            for w in box["whiskers"]:
                w.set(color=whisk, linewidth=1.0)
            for cap in box["caps"]:
                cap.set(color=whisk, linewidth=1.0)

            # Optional jitter points
            if show_points:
                for i, dname in enumerate(designs, start=1):
                    y = sub.loc[sub["design"] == dname, "agent_total_price"].dropna().to_numpy()
                    if y.size == 0:
                        continue
                    jitter = rng.uniform(-0.10, 0.10, size=y.size)
                    ax.scatter(
                        np.full(y.shape, i, dtype=float) + jitter,
                        y,
                        s=8,
                        facecolors="none",
                        edgecolors="#4D4D4D",
                        alpha=0.35,
                        linewidths=0.6,
                        zorder=4,
                    )

            # Benchmark market value triangles
            bench_vals = [np.nan] * len(designs)
            if benchmark is not None:
                bench_col = "avg_buy_price" if side == "buy" else "avg_sell_price"

                if bench_col in benchmark.columns:
                    bench_series = benchmark[bench_col].copy()
                    bench_series.index = bench_series.index.astype(str)

                    for i, dname in enumerate(designs):
                        if str(dname) in bench_series.index:
                            bench_vals[i] = float(bench_series.loc[str(dname)])

                    for xi, dname, v in zip(x, designs, bench_vals):
                        if pd.isna(v):
                            continue
                        ax.scatter(
                            xi,
                            v,
                            marker="^",
                            s=55,
                            facecolor="#B0B0B0",
                            edgecolor=edge,
                            linewidth=0.8,
                            zorder=5,
                            alpha=1,
                        )

            ylabel = f"{side.capitalize()} price (€/MWh)"
            ax.set_ylabel(ylabel, fontsize=fontsize)
            ax.set_xticks(x)
            ax.set_xticklabels(designs, fontsize=fontsize)
            ax.tick_params(axis="y", labelsize=fontsize)
            ax.grid(True, axis="y", color=grid, linewidth=0.7, alpha=0.7)
            ax.grid(False, axis="x")

            if ylim_side is not None:
                ax.set_ylim(ylim_side)

            handles = [
                Line2D(
                    [0], [0],
                    marker="^",
                    linestyle="None",
                    markerfacecolor="#B0B0B0",
                    markeredgecolor=edge,
                    markersize=8,
                    label="Market value",
                ),
            ]
            ax.legend(handles=handles, loc="best", frameon=True, framealpha=0.95, fontsize=fontsize)

            # Summary table
            medians, q1s, q3s, market_vals, market_gaps = [], [], [], [], []
            for i, dname in enumerate(designs):
                y = sub.loc[sub["design"] == dname, "agent_total_price"].dropna()
                if len(y) == 0:
                    medians.append("")
                    q1s.append("")
                    q3s.append("")
                else:
                    medians.append(f"{int(round(y.median()))}")
                    q1s.append(f"{int(round(y.quantile(0.25)))}")
                    q3s.append(f"{int(round(y.quantile(0.75)))}")

                v = bench_vals[i]
                market_vals.append("" if pd.isna(v) else f"{int(round(v))}")

                if pd.isna(v) or medians[i] == "":
                    market_gaps.append("")
                else:
                    market_gaps.append(f"{int(round(v - float(medians[i])))}")

            if benchmark is not None:
                summary_str = pd.DataFrame(
                    {
                        d: [
                            f"{int(round(bar_vals[i]))}",
                            medians[i],
                            market_vals[i],
                            market_gaps[i],
                        ]
                        for i, d in enumerate(designs)
                    },
                    index=[
                        "Total energy [MWh]",
                        "Median price [€/MWh]",
                        "Market value [€/MWh]",
                        "Market gap [€/MWh]",
                    ],
                )
            else:
                summary_str = pd.DataFrame(
                    {
                        d: [
                            f"{int(round(bar_vals[i]))}",
                            medians[i],
                            f"{q1s[i]} | {q3s[i]}",
                        ]
                        for i, d in enumerate(designs)
                    },
                    index=[
                        "Total energy [MWh]",
                        "Median price [€/MWh]",
                        "Q1 | Q3 [€/MWh]",
                    ],
                )

            tbl = ax_tbl.table(
                cellText=summary_str[designs].values,
                rowLabels=summary_str.index,
                # colLabels=designs,
                loc="center",
                cellLoc="center",
                rowLoc="left",
            )
            tbl.auto_set_font_size(False)
            tbl.set_fontsize(9)
            tbl.scale(1.0, 1.25)

            for (r, c), cell in tbl.get_celld().items():
                cell.set_edgecolor("#B5B5B5")
                cell.set_linewidth(0.8)

                cell.set_facecolor(zebra_a if r % 2 == 1 else zebra_b)
                if c == -1:
                    cell.set_text_props(ha="left", color=edge)

            os.makedirs(os.path.dirname(savepath_side), exist_ok=True)
            fig.savefig(savepath_side, dpi=dpi, bbox_inches="tight")
            return fig

        # Run for exactly this market_name
        df_long = _collect_long_for_market(market_name)
        if df_long.empty:
            raise ValueError(
                f"No data found for market_name={market_name!r}. "
                f"Check available market keys in total_balancing."
            )

        if benchmark is not None:
            benchmark = benchmark.copy()
            benchmark.index = pd.to_datetime(benchmark["timestamp"], utc=True, unit="s")
            benchmark["price_buy"] = (
                    benchmark["market"] + benchmark["premium_buy"] + benchmark["grid_buy"] + benchmark["levies_buy"]
            )
            benchmark["price_sell"] = (
                    benchmark["market"] - benchmark["premium_sell"] - benchmark["grid_sell"] - benchmark["levies_sell"]
            )

            df_b = df_long.groupby(by=["design", "timestep", "side"])["q_net"].sum().reset_index()
            df_b["q_net"] *= ENERGY_SCALE

            df_buy = df_b[df_b["side"] == "buy"].copy()
            df_buy = df_buy.merge(benchmark[["price_buy"]], left_on="timestep", right_index=True, how="left")
            df_buy["cost"] = df_buy["q_net"] * df_buy["price_buy"]

            df_sell = df_b[df_b["side"] == "sell"].copy()
            df_sell = df_sell.merge(benchmark[["price_sell"]], left_on="timestep", right_index=True, how="left")
            df_sell["revenue"] = df_sell["q_net"] * df_sell["price_sell"]

            buy_avg_prices = df_buy.groupby("design").apply(
                lambda x: (x["cost"].sum() / x["q_net"].sum()) if x["q_net"].sum() != 0 else np.nan
            ).rename("avg_buy_price")

            sell_avg_prices = df_sell.groupby("design").apply(
                lambda x: (x["revenue"].sum() / x["q_net"].sum()) if x["q_net"].sum() != 0 else np.nan
            ).rename("avg_sell_price")

            results_b = pd.concat([buy_avg_prices, sell_avg_prices], axis=1)
        else:
            results_b = None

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
                benchmark=results_b,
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
                benchmark=results_b,
                title=f"{market_name} - sell prices ({price_mode})",
                savepath_side=sp,
                ylim_side=ylim_sell,
            )

        return result_figs

    @decorator_plot_function
    def plot_equity_index_paper(
            self,
            savepath: str = "figures/equity_index.pdf",
            dpi: int = 300,
            colors: dict | None = None,
            **kwargs,
    ):
        total_balancing = super().get_plotting_data(data_name="weighted_pricing")

        # Config
        fontsize = kwargs.get("fontsize", 10)
        figsize = kwargs.get("figsize", (14, 7))
        market_name = kwargs.get("market_name", "intraday")
        price_mode = kwargs.get("price_mode", "net_direction")
        bw_adjust = kwargs.get("bw_adjust", 1.0)

        # Style
        edge = "#2F2F2F"
        whisk = "#6B6B6B"
        grid = "#C9C9C9"
        box_face = "#FFFFFF"
        fallback_color = "#D9D9D9"

        def _extract_design_id(s) -> int | None:
            s = str(s)
            if s.strip().isdigit():
                return int(s.strip())
            m = re.search(r"(\d+)_", s)
            if m:
                return int(m.group(1))
            m = re.search(r"\b(\d+)\b", s)
            if m:
                return int(m.group(1))
            return None

        def _pick_market_df(per_market: dict, wanted: str):
            wanted_l = wanted.strip().lower()
            for k, v in per_market.items():
                if str(k).strip().lower() == wanted_l:
                    return k, v
            for k, v in per_market.items():
                if wanted_l in str(k).strip().lower():
                    return k, v
            return None, None

        # Collect per-household annual bills
        all_bills = []
        metrics = {}

        for scenario_name, per_market in total_balancing.items():
            if not isinstance(per_market, dict):
                continue

            design_id = _extract_design_id(scenario_name)
            if design_id is None:
                continue

            _, df = _pick_market_df(per_market, market_name)
            if df is None or len(df) == 0:
                continue

            d = df.copy()

            # Keep commented if intentionally disabled
            # if "price_mode" in d.columns:
            #     d = d[d["price_mode"] == price_mode].copy()
            # if d.empty:
            #     continue

            agent_col = c.TC_ID_AGENT if c.TC_ID_AGENT in d.columns else "id_agent"
            if agent_col not in d.columns:
                continue

            d["q_net"] = pd.to_numeric(d["q_net"], errors="coerce")
            d["total_price"] = pd.to_numeric(d["total_price"], errors="coerce")
            d = d.dropna(subset=[agent_col, "side", "q_net", "total_price"])
            if d.empty:
                continue

            d["q_net"] = d["q_net"].abs()
            d = d[d["q_net"] > 0]
            if d.empty:
                continue

            # Bill per transaction in EUR
            d["bill_eur"] = d["q_net"] * d["total_price"] * c.EURe7_TO_EUR
            d.loc[d["side"] == "sell", "bill_eur"] *= -1

            annual = (
                d.groupby(agent_col)["bill_eur"]
                .sum()
                .reset_index()
                .rename(columns={"bill_eur": "annual_bill_eur"})
            )
            annual["design_id"] = design_id
            annual["design"] = str(design_id)

            all_bills.append(annual)

            bills = annual["annual_bill_eur"].to_numpy()
            p10, p50, p90 = np.percentile(bills, [10, 50, 90])
            spread = p90 - p10
            neg_share = float((bills < 0).mean() * 100.0)

            metrics[design_id] = {
                "P10": float(p10),
                "Median": float(p50),
                "P90": float(p90),
                "Spread": float(spread),
                "NegSharePct": float(neg_share),
                "N": int(len(bills)),
            }

        if not all_bills:
            print(f"No data found for market '{market_name}' with price_mode '{price_mode}'")
            return {}

        combined_df = pd.concat(all_bills, ignore_index=True)

        design_ids = sorted(combined_df["design_id"].unique())
        design_order = [str(i) for i in design_ids]

        if colors is None:
            colors = {d: fallback_color for d in design_order}

        baseline_id = 1 if 1 in metrics else design_ids[0]
        baseline_spread = metrics[baseline_id]["Spread"]

        # Summary table
        summary_df = pd.DataFrame(
            {
                "Median [€]": {str(i): metrics[i]["Median"] for i in design_ids},
                "P10 [€]": {str(i): metrics[i]["P10"] for i in design_ids},
                "P90 [€]": {str(i): metrics[i]["P90"] for i in design_ids},
                "P90–P10 [€]": {str(i): metrics[i]["Spread"] for i in design_ids},
                f"Δ(P90–P10) vs D{baseline_id} [€]": {
                    str(i): metrics[i]["Spread"] - baseline_spread for i in design_ids
                },
            }
        ).T

        summary_fmt = summary_df.copy()
        eur_rows = [
            "Median [€]",
            "P10 [€]",
            "P90 [€]",
            "P90–P10 [€]",
            f"Δ(P90–P10) vs D{baseline_id} [€]",
        ]
        summary_fmt.loc[eur_rows] = np.rint(summary_fmt.loc[eur_rows]).astype(int)

        summary_str = summary_fmt.copy().astype(object)
        for r in summary_str.index:
            for ccol in summary_str.columns:
                summary_str.loc[r, ccol] = f"{int(summary_str.loc[r, ccol])}"

        # Figure layout
        fig = plt.figure(figsize=figsize, layout="constrained")
        gs = fig.add_gridspec(nrows=2, ncols=1, height_ratios=[4.8, 1.6])

        ax = fig.add_subplot(gs[0])
        ax_tbl = fig.add_subplot(gs[1])
        ax_tbl.axis("off")

        # Use seaborn so the violin shape stays unchanged
        palette = {d: colors.get(d, fallback_color) for d in design_order}

        sns.violinplot(
            data=combined_df,
            x="design",
            y="annual_bill_eur",
            order=design_order,
            hue="design",
            palette=palette,
            dodge=False,
            legend=False,
            inner=None,
            cut=0,
            bw_adjust=bw_adjust,
            scale="width",
            linewidth=1,
            ax=ax,
        )

        # Make violin bodies semi-transparent and set edge styling
        for coll in ax.collections:
            try:
                coll.set_alpha(0.8)
                coll.set_edgecolor(edge)
                coll.set_linewidth(1.0)
            except Exception:
                pass

        # Neutral inner boxplot overlay
        data_by_design = [
            combined_df.loc[combined_df["design"] == d, "annual_bill_eur"].dropna().to_numpy()
            for d in design_order
        ]
        box = ax.boxplot(
            data_by_design,
            positions=np.arange(len(design_order)),
            widths=0.18,
            patch_artist=True,
            showfliers=False,
            whis=1.5,
        )

        for b in box["boxes"]:
            b.set(facecolor=box_face, edgecolor=edge, linewidth=1.0, alpha=0.95)
        for m in box["medians"]:
            m.set(color=edge, linewidth=1.6)
        for w in box["whiskers"]:
            w.set(color=whisk, linewidth=1.0)
        for ccap in box["caps"]:
            ccap.set(color=whisk, linewidth=1.0)

        # P10 / P90 ticks
        tick_w = 0.12
        for xi, did in enumerate(design_ids):
            vals = combined_df.loc[combined_df["design_id"] == did, "annual_bill_eur"].to_numpy()
            p10, p90 = np.percentile(vals, [10, 90])
            ax.plot([xi - tick_w / 2, xi + tick_w / 2], [p10, p10], color=edge, lw=2.0, zorder=6)
            ax.plot([xi - tick_w / 2, xi + tick_w / 2], [p90, p90], color=edge, lw=2.0, zorder=6)

        # Axes formatting
        ax.set_ylabel("Annual Net Electricity Bill [€]", fontsize=fontsize)
        ax.set_xlabel("")
        ax.grid(True, axis="y", color=grid, linewidth=0.7, alpha=0.7)
        ax.grid(False, axis="x")
        ax.set_axisbelow(True)

        if (combined_df["annual_bill_eur"] < 0).any():
            ax.axhline(0, linewidth=1.2, color="#8A8A8A", linestyle="--", zorder=0)

        ax.set_xticks(np.arange(len(design_order)))
        ax.set_xticklabels(design_order)

        handles = [
            Patch(facecolor="#BDBDBD", edgecolor=edge, alpha=0.45, label="Distribution"),
            Line2D([0], [0], color=edge, lw=1.6, label="Median & IQR"),
            Line2D([0], [0], color=edge, lw=0, marker="_", markersize=14, label="P10 & P90"),
        ]
        ax.legend(handles=handles, loc="upper left", frameon=True, framealpha=0.95)

        # Table below
        tbl = ax_tbl.table(
            cellText=summary_str[design_order].values,
            rowLabels=summary_str.index.tolist(),
            loc="center",
            cellLoc="center",
            rowLoc="left",
        )
        tbl.auto_set_font_size(False)
        tbl.set_fontsize(11)
        tbl.scale(1.0, 1.25)

        zebra_a = "#FFFFFF"
        zebra_b = "#FAFAFA"
        for (r, cidx), cell in tbl.get_celld().items():
            cell.set_edgecolor("#B5B5B5")
            cell.set_linewidth(0.8)
            cell.set_facecolor(zebra_a if r % 2 == 1 else zebra_b)
            if cidx == -1:
                cell.set_text_props(ha="left", color=edge)

        if savepath:
            os.makedirs(os.path.dirname(savepath), exist_ok=True)
            fig.savefig(savepath, dpi=dpi, bbox_inches="tight")

        plt.show()

        return {"equity_index": fig, "equity_index_table": summary_df}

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

    @decorator_plot_function
    def plot_agent_cost_matrix_paper(
            self,
            plants: list = (c.P_PV, c.P_HP, c.P_EV),
            savepath: str = "figures/agent_cost_matrix.pdf",
            dpi: int = 300,
            market_name: str = "intraday",
            **kwargs,
    ):
        """
        Create a matrix plot showing average specific costs per agent type.

        Args:
            savepath (str): Path to save the generated figure.
            dpi (int): Dots per inch for the saved figure.
            market_name (str): Name of the market to analyze.
            **kwargs: Additional arguments to customize the plot.

        Returns:
            matplotlib.figure.Figure: A figure containing the agent cost matrix plot.
        """
        import json
        import matplotlib.colors as mcolors

        # --- Styling (consistent with paper plots) ---
        edge = "#2F2F2F"
        grid = "#C9C9C9"
        fontsize = kwargs.get("fontsize", 20)
        figsize = kwargs.get("figsize", (14, 10))

        def _agents_statistics(results_path, plants):
            """Extract agent statistics from a scenario path."""
            import hamlet.constants as c
            plant_count = pd.DataFrame(columns=[c.TC_ID_AGENT, 'bus'])

            agents_path = os.path.join(results_path, 'agents')
            if not os.path.exists(agents_path):
                return {}

            agent_types = [name for name in os.listdir(agents_path)
                           if os.path.isdir(os.path.join(agents_path, name))]

            for agent_type in agent_types:
                agent_type_path = os.path.join(agents_path, agent_type)
                agents = [name for name in os.listdir(agent_type_path)
                          if os.path.isdir(os.path.join(agent_type_path, name))]

                for agent in agents:
                    agent_path = os.path.join(agent_type_path, agent)
                    index_in_df = len(plant_count)
                    plant_count.loc[index_in_df, c.TC_ID_AGENT] = agent

                    try:
                        with open(os.path.join(agent_path, 'plants.json')) as file:
                            plants_config = json.load(file)
                        with open(os.path.join(agent_path, 'account.json')) as file:
                            account_config = json.load(file)

                        plant_count.loc[index_in_df, 'bus'] = account_config['general']['bus']

                        for plant in plants_config.keys():
                            plant_type = plants_config[plant]['type']
                            if plant_type not in plants:
                                continue
                            if plant_type not in plant_count.columns:
                                plant_count[plant_type] = 0
                            plant_count.loc[index_in_df, plant_type] = int(plants_config[plant]['num'])

                    except (FileNotFoundError, json.JSONDecodeError, KeyError):
                        continue

            plant_count = plant_count.fillna(0)
            plant_count.index = plant_count[c.TC_ID_AGENT]
            plant_count.drop(c.TC_ID_AGENT, axis=1, inplace=True)

            # Create distribution dictionary
            distribution_dict = {"-": []}
            for agent_id in plant_count.index:
                key_components = []
                for plant_type in plant_count.columns:
                    if plant_type != 'bus' and int(plant_count.loc[agent_id, plant_type]) > 0:
                        key_components.append(plant_type)

                if key_components:
                    key_name = '+'.join(sorted(key_components))
                    if key_name not in distribution_dict:
                        distribution_dict[key_name] = []
                    distribution_dict[key_name].append(agent_id)
                else:
                    distribution_dict["-"].append(agent_id)

            return distribution_dict

        def _calculate_average_price(agents_list, transactions):
            """Calculate the average specific price for a list of agents."""
            import hamlet.constants as c
            # Filter for agents in agents_list
            transactions = transactions[transactions[c.TC_ID_AGENT].isin(agents_list)]

            transactions['costs'] = transactions['total_price'] * transactions['q_net'] * c.EURe7_TO_EUR
            transactions['energy'] = transactions['q_net'] * c.WH_TO_MWH

            numeric_cols = transactions.select_dtypes(include=[np.number]).columns
            sums = transactions.groupby('side')[numeric_cols].sum()

            totals = sums['costs'] / sums['energy']
            return totals.get('buy', np.nan)

        # Get agent statistics from first scenario
        first_scenario_path = os.path.dirname(list(self.path.values())[0])
        plant_setup_dict = _agents_statistics(first_scenario_path, plants)
        plant_setup_dict = dict(sorted(plant_setup_dict.items(),
                                       key=lambda x: (len(x[0].split('+')), x[0])))

        if not plant_setup_dict:
            raise ValueError("No agent statistics found. Check data structure.")

        # Initialize results dataframe
        scenario_names = list(self.path.keys())
        price_matrix = pd.DataFrame(
            columns=list(plant_setup_dict.keys()),
            index=scenario_names
        )

        # Calculate prices for each scenario and agent type# Get totals transactions
        transactions = super().get_plotting_data(data_name='weighted_pricing')
        for scenario_name, trans in transactions.items():
            market_key = next((key for key in trans.keys() if key.endswith(market_name)), None)
            if market_key:
                trans = trans[market_key]
            try:
                for agent_type, agent_list in plant_setup_dict.items():
                    price = _calculate_average_price(agent_list, trans)
                    price_matrix.loc[scenario_name, agent_type] = price

            except Exception as e:
                print(f"Error processing {scenario_name}: {e}")
                continue

        # Convert to numeric and handle missing values
        price_matrix = price_matrix.apply(pd.to_numeric, errors='coerce')

        # Create plant availability matrix for table
        unique_plants = set()
        for key in plant_setup_dict.keys():
            if key == '-':
                continue
            unique_plants.update(key.split("+"))
        unique_plants = sorted(unique_plants)

        plant_availability = {plant: [] for plant in unique_plants}
        for plant in unique_plants:
            for agent_type in plant_setup_dict.keys():
                if plant in agent_type.split("+"):
                    plant_availability[plant].append('✓')
                else:
                    plant_availability[plant].append('—')

        # --- Create figure with paper styling ---
        fig = plt.figure(figsize=figsize, layout="constrained")
        gs = fig.add_gridspec(nrows=2, ncols=1, height_ratios=[4, 1.2])

        ax = fig.add_subplot(gs[0])
        ax_tbl = fig.add_subplot(gs[1])
        ax_tbl.axis("off")

        # Create diverging colormap centered on benchmark (first scenario, first agent type)
        if not price_matrix.empty and price_matrix.shape[0] > 0 and price_matrix.shape[1] > 0:
            baseline = price_matrix.iloc[0].replace(0, np.nan)  # avoid division by zero
            rel = (price_matrix.divide(baseline, axis=1) - 1.0) * 100.0  # percent
            rel = rel.replace([np.inf, -np.inf], np.nan).fillna(0.0)

            # Symmetric color limits around 0%
            lim = np.nanmax(np.abs(rel.values))
            if not np.isfinite(lim) or lim == 0:
                lim = 1.0  # fallback, avoids vmin=vmax

            norm = mcolors.TwoSlopeNorm(vmin=-lim, vcenter=0.0, vmax=lim)
            im = ax.imshow(
                rel.values,
                cmap="RdBu_r",
                norm=norm,
                aspect="auto",
            )

            # Colorbar in percent
            cbar = fig.colorbar(im, ax=ax, shrink=0.8)
            cbar.set_label("vs Design 1 [%]", fontsize=fontsize)

            # Annotate cells with absolute values (€/MWh), but choose text color by background intensity
            for i in range(price_matrix.shape[0]):
                for j in range(price_matrix.shape[1]):
                    val_abs = price_matrix.iloc[i, j]
                    val_rel = rel.iloc[i, j]

                    if not np.isfinite(val_abs):
                        continue

                    # simple contrast rule: dark background -> white text
                    text_color = "white" if abs(val_rel) > 0.6 * lim else "black"

                    ax.text(
                        j, i, f"{val_abs:.0f}",
                        ha="center", va="center",
                        fontsize=fontsize - 2,
                        color=text_color,
                    )

            # Set ticks and labels
            ax.set_xticks(range(len(plant_setup_dict)))
            ax.set_xticklabels([])  # column counts shown as the table header below instead
            ax.set_yticks(range(len(scenario_names)))
            ax.set_yticklabels(scenario_names, fontsize=fontsize)

            # Style axes
            # ax.set_xlabel("Agent Type", fontsize=fontsize)
            ax.set_ylabel("Market Design", fontsize=fontsize)

            # Remove spines for cleaner look
            for spine in ax.spines.values():
                spine.set_visible(False)

            # Add grid lines
            ax.grid(False)  # turns off both major/minor grid
            ax.set_xticks(np.arange(-0.5, len(plant_setup_dict), 1), minor=True)
            ax.set_yticks(np.arange(-0.5, len(scenario_names), 1), minor=True)
            ax.grid(which="minor", color="white", linestyle='-', linewidth=2)
            ax.tick_params(which="minor", size=0)

        # Create plant availability table
        if plant_availability and plant_setup_dict:
            tbl = ax_tbl.table(
                cellText=[plant_availability[plant] for plant in unique_plants],
                rowLabels=unique_plants,
                colLabels=[f"n={len(x)}" for x in plant_setup_dict.values()],
                loc='center',
                cellLoc='center',
            )

            tbl.auto_set_font_size(False)
            tbl.set_fontsize(fontsize - 1)
            tbl.scale(1.0, 2.0)

            # Style table
            for (r, c), cell in tbl.get_celld().items():
                cell.set_edgecolor(grid)
                cell.set_linewidth(0.8)

                if r == -1:  # Header row
                    cell.set_facecolor("#F0F0F0")
                    cell.set_text_props(weight='bold')
                elif c == -1:  # Row labels
                    cell.set_facecolor("#F8F8F8")
                    cell.set_text_props(ha="left")
                else:
                    cell.set_facecolor("#FFFFFF")

        # Save and show
        os.makedirs(os.path.dirname(savepath), exist_ok=True)
        fig.savefig(savepath, dpi=dpi, bbox_inches="tight")
        plt.show()

        return fig