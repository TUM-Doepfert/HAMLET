from matplotlib.lines import Line2D
import matplotlib.pyplot as plt
from matplotlib.patches import Patch
import numpy as np
import os
import pandas as pd
import pandapower.plotting.plotly as pplotly
import hamlet.constants as c
from hamlet.analyzer.plotter_base import PlotterBase, decorator_plot_function


class GridPlotter(PlotterBase):
    def __init__(self, path: dict, config: dict, data_processor):
        super().__init__(path=path, config=config, data_processor=data_processor, name_subdirectory='grids')

        # Initialize specific grid paths for active grids in the configuration.
        self.specific_grid_path = {}

        for scenario_name, grid_config in config['grids'].items():
            for grid_type, grid_details in grid_config.items():
                # Ensure the grid type exists in the specific path dictionary
                if grid_type not in self.specific_grid_path:
                    self.specific_grid_path[grid_type] = {}

                # Add the grid path if the grid type is active
                if grid_details['active']:
                    self.specific_grid_path[grid_type][scenario_name] = os.path.join(path[scenario_name], grid_type)

    def plot_all(self, **kwargs):
        """Plot all results for active grids based on configuration."""
        for grid_type, path_dict in self.specific_grid_path.items():
            if path_dict:
                plot_functions = [func for func in dir(self) if callable(getattr(self, func)) and
                                  func.startswith('plot_' + grid_type)]

                # Execute all plot functions for the grid type
                for func in plot_functions:
                    getattr(self, func)(**kwargs)

    @decorator_plot_function
    def plot_electricity_transformer_loading(self, dates: list = None, **kwargs):
        """
        Generate a plot of transformer loading percentages for all scenarios.

        Description:
            Combines transformer loading data from all scenarios and plots it on a single graph.
            Each scenario's data is plotted as a separate line, showing loading percentages over time.

        Returns:
            matplotlib.figure.Figure: The figure containing the plot of transformer loading percentages.
        """
        trafo_loading_dict = super().get_plotting_data(data_name='electricity_transformer_loading')

        # Combine transformer loading data from all scenarios
        trafo_loading = pd.concat(trafo_loading_dict.values(), axis=1)
        if dates:
            trafo_loading = trafo_loading.loc[dates[0]:dates[1]]

        # Create a single plot
        fig, ax = plt.subplots(figsize=(10, 6), layout="constrained")
        trafo_loading.plot(
            ax=ax,
            xlabel='',
            ylabel='Loading Percentage [%]',
            title='Transformer Loading Percentage',
            alpha=0.5,
        )

        # Tighten layout and display the plot
        fig.tight_layout()
        plt.show()

        return fig

    @decorator_plot_function
    def plot_load_duration_curve(
            self,
            absolute: bool = False,
            power: int = 1,
            limit: int = None,
            max_loading: int | None = None,
            savepath: str = "./figures/load_duration_curve.pdf",
            dpi: int = 300,
            colors: dict | None = None,
            **kwargs,
    ):
        """
        Plot load duration curves for all scenarios.
        """
        ldc_dict = super().get_plotting_data(data_name="electricity_transformer_loading")

        # Combine transformer loading data from all scenarios
        ldc = pd.concat(ldc_dict.values(), axis=1)
        cols = [str(c) for c in ldc.columns]
        ldc.columns = cols

        if absolute:
            ldc = ldc.abs().apply(lambda x: x.sort_values(ascending=False).values)
            if max_loading:
                print(f"Times per year with load above {max_loading}%: {(ldc > max_loading).sum().to_dict()}")
        else:
            ldc = ldc.apply(lambda x: x.sort_values(ascending=False).values)

        ldc *= power
        ldc.reset_index(drop=True, inplace=True)

        if limit is not None:
            if limit > 0:
                ldc = ldc.head(limit)
            elif limit < 0:
                ldc = ldc.tail(-limit)

        if colors is None:
            colors = {c: None for c in cols}

        # Cycle through line styles
        line_styles = ["-", "--", "-.", ":"]
        scenario_linestyles = {
            scenario: line_styles[i % len(line_styles)]
            for i, scenario in enumerate(cols)
        }

        fig, ax = plt.subplots(figsize=(14, 10), layout="constrained")

        ylabel = "Loading Percentage [%]" if power == 1 else f"Loading Percentage x {power} [%]"

        for scenario in cols:
            ax.plot(
                ldc.index,
                ldc[scenario],
                label=scenario,
                color=colors.get(scenario, None),
                linestyle=scenario_linestyles[scenario],
                linewidth=1.5,
                alpha=0.7,
                solid_capstyle="round",
                dash_capstyle="round",
                zorder=3,
            )

        ax.set_xlabel("", fontsize=14)
        ax.set_ylabel(ylabel, fontsize=14)
        ax.tick_params(axis='x', labelsize=14)
        ax.tick_params(axis='y', labelsize=14)

        grid_c = "#D7D7D7"
        threshold_c = "#8A8A8A"

        ax.grid(True, axis="y", color=grid_c, linewidth=0.7, alpha=0.7, zorder=0)
        ax.grid(True, axis="x", color=grid_c, linewidth=0.7, alpha=0.7, zorder=0)
        # ax.grid(False, axis="x")

        # if absolute:
        #     ax.axhline(
        #         max_loading * power,
        #         linewidth=1.1,
        #         color=threshold_c,
        #         linestyle="--",
        #         alpha=0.8,
        #         zorder=1,
        #     )

        ax.margins(x=0.01)
        ax.set_xlim(left=0, right=len(ldc) - 1)

        legend = ax.legend(
            loc="upper right",
            ncol=2,
            frameon=True,
            framealpha=0.95,
            edgecolor="#2F2F2F",
            fontsize=14,
            handlelength=2.8,
            columnspacing=1.2,
            borderpad=0.5,
            labelspacing=0.5,
        )

        for line in legend.get_lines():
            line.set_linewidth(2.4)

        os.makedirs(os.path.dirname(savepath), exist_ok=True)
        fig.savefig(savepath, dpi=dpi, bbox_inches="tight")
        plt.show()

        return fig

    @decorator_plot_function
    def plot_power_boxplot(self, absolute: bool = False, power: int = 1, operational: float = 0.15, hours_above: float = 1, **kwargs):
        """
        Plot boxplots of transformer loading and a summary table below.

        Args:
            absolute: If True, uses absolute loading values.
            power: Scaling factor applied to loading values.
            operational: Quantile tail for "Operational Load".
                Example: operational=0.05 -> Operational Load = 95th percentile.

        Returns:
            matplotlib.figure.Figure
        """
        power_dict = super().get_plotting_data(data_name="electricity_transformer_loading")

        # Combine transformer loading data from all scenarios (columns = scenarios/designs)
        power_data = pd.concat(power_dict.values(), axis=1)
        if absolute:
            power_data = power_data.abs()

        power_data = power_data * power

        # Build summary as a DataFrame (rows = metrics, columns = scenarios/designs)
        op_q = 1.0 - operational  # operational=0.15 -> 0.85 quantile
        summary_df = pd.DataFrame({
            "Peak Load [%]": power_data.max(),
            "Operational Load [%]": power_data.quantile(op_q),
            f"Hours > {100*hours_above}% [%]": (power_data > 100).sum(),
        }).T

        # Format
        summary_fmt = summary_df.copy()
        summary_fmt.loc["Peak Load [%]"] = summary_fmt.loc["Peak Load [%]"].round().astype(int)
        summary_fmt.loc["Operational Load [%]"] = summary_fmt.loc["Operational Load [%]"].round().astype(int)
        summary_fmt.loc[f"Hours > {100*hours_above}% [%]"] = summary_fmt.loc[f"Hours > {100*hours_above}% [%]"].astype(int)

        # Convert to strings to force integer display in the table
        summary_str = summary_fmt.applymap(lambda v: f"{int(v)}")

        # Figure with two axes (plot + table)
        fig = plt.figure(figsize=(10, 7), layout="constrained")
        gs = fig.add_gridspec(nrows=2, ncols=1, height_ratios=[4.5, 1.3])

        ax = fig.add_subplot(gs[0])
        ax_tbl = fig.add_subplot(gs[1])
        ax_tbl.axis("off")

        # Boxplot
        ylabel = "Loading Percentage [%]" if power == 1 else f"Loading Percentage x {power} [%]"
        power_data.plot.box(
            ax=ax,
            ylabel=ylabel,
            title="Transformer Power",
            grid=True,
        )

        # Operational peak load triangles
        cols = list(power_data.columns)
        x = np.arange(1, len(cols) + 1)
        y = summary_df.loc["Operational Load [%]", cols].to_numpy(dtype=float)

        ax.scatter(
            x, y,
            marker="^",
            s=60,  # markersize equivalent
            facecolor="gold",
            edgecolor="black",
            label="Operational load",
            zorder=5,
        )

        # Table
        tbl = ax_tbl.table(
            cellText=summary_str.values,
            rowLabels=summary_str.index,
            loc="center",
            cellLoc="center",
        )
        tbl.auto_set_font_size(False)
        tbl.set_fontsize(9)
        tbl.scale(1, 1.2)

        # Save + show
        ax.legend(loc="upper left", frameon=True)
        fig.savefig("figures/grid_power_boxplot_absolute.png", dpi=300)
        plt.show()

        return fig

    @decorator_plot_function
    def plot_power_boxplot_paper(
            self,
            absolute: bool = False,
            power: int = 1,
            operational: float = 0.15,
            hours_above: float = 1.0,
            savepath: str = "./figures/power_flow.pdf",
            dpi: int = 300,
            colors: dict | None = None,
            **kwargs,
    ):
        power_dict = super().get_plotting_data(data_name="electricity_transformer_loading")

        power_data = pd.concat(power_dict.values(), axis=1)
        if absolute:
            power_data = power_data.abs()
        power_data = power_data * power

        cols = [str(c) for c in power_data.columns]
        power_data.columns = cols

        threshold = 100.0 * hours_above
        op_q = 1.0 - operational

        summary_df = pd.DataFrame(
            {
                "Peak Load [%]": power_data.max(),
                "Median Load [%]": power_data.median(),
                "Operational Load [%]": power_data.quantile(op_q),
                f"Time > {int(threshold)}% [%]": round((power_data > threshold).sum() / power_data.shape[0] * 100).astype(int),
            }
        ).T

        summary_display = summary_df.copy()
        summary_display.loc["Peak Load [%]"] = np.rint(summary_display.loc["Peak Load [%]"]).astype(int)
        summary_display.loc["Median Load [%]"] = np.rint(summary_display.loc["Median Load [%]"]).astype(int)
        summary_display.loc["Operational Load [%]"] = np.rint(summary_display.loc["Operational Load [%]"]).astype(int)
        summary_display.loc[f"Time > {int(threshold)}% [%]"] = summary_display.loc[
            f"Time > {int(threshold)}% [%]"
        ]

        def _fmt(v, row_name):
            # if row_name == f"Time > {int(threshold)}% [%]":
            #     return f"{v:.1f}"
            return f"{int(v)}"

        summary_str = summary_display.copy()
        for row in summary_str.index:
            summary_str.loc[row] = summary_str.loc[row].map(lambda v, r=row: _fmt(v, r))

        # fallback colors if none provided
        if colors is None:
            colors = {c: "#DCE9F7" for c in cols}

        # style defaults
        edge = "#2F2F2F"
        whisk = "#6B6B6B"
        grid = "#C9C9C9"
        threshold_color = "#8A8A8A"

        # Figure layout
        fig = plt.figure(figsize=(14, 7), layout="constrained")
        gs = fig.add_gridspec(nrows=2, ncols=1, height_ratios=[4.8, 1.4])

        ax = fig.add_subplot(gs[0])
        ax_tbl = fig.add_subplot(gs[1])
        ax_tbl.axis("off")

        data = [power_data[c].dropna().to_numpy() for c in cols]
        box = ax.boxplot(
            data,
            labels=cols,
            patch_artist=True,
            widths=0.5,
            showfliers=True,
            whis=1.5,
        )

        # scenario-specific box colors
        for i, b in enumerate(box["boxes"]):
            scenario = cols[i]
            facecolor = colors.get(scenario, "#DCE9F7")
            b.set(facecolor=facecolor, edgecolor=edge, linewidth=1.0, alpha=0.7)

        for m in box["medians"]:
            m.set(color=edge, linewidth=1.6)

        for w in box["whiskers"]:
            w.set(color=whisk, linewidth=1.0)

        for c in box["caps"]:
            c.set(color=whisk, linewidth=1.0)

        for f in box["fliers"]:
            f.set(
                marker="o",
                markersize=4,
                markerfacecolor="none",
                markeredgecolor="#4D4D4D",
                alpha=0.6,
            )

        ylabel = "Loading Percentage [%]" if power == 1 else f"Loading Percentage x {power} [%]"
        ax.set_ylabel(ylabel)

        ax.grid(True, axis="y", color=grid, linewidth=0.7, alpha=0.7)
        ax.grid(False, axis="x")

        ax.axhline(threshold, linewidth=1.2, color=threshold_color, linestyle="--", zorder=0)

        # operational-load markers in matching scenario colors
        x = np.arange(1, len(cols) + 1)
        y = summary_df.loc["Operational Load [%]", cols].to_numpy(dtype=float)
        for xi, yi, scenario in zip(x, y, cols):
            ax.scatter(
                xi,
                yi,
                marker="^",
                s=55,
                facecolor="#B0B0B0",
                edgecolor=edge,
                linewidth=0.8,
                zorder=5,
            )

        handles = [
            Line2D(
                [0], [0],
                marker="^",
                linestyle="None",
                markerfacecolor="#B0B0B0",
                markeredgecolor=edge,
                markersize=8,
                label=f"Operational load (q={op_q:.2f})",
            ),
            Line2D(
                [0], [0],
                color=threshold_color,
                linestyle="--",
                linewidth=1.2,
                label=f"Threshold {int(threshold)}%",
            ),
        ]
        ax.legend(handles=handles, loc="upper left", frameon=True, framealpha=0.95)

        tbl = ax_tbl.table(
            cellText=summary_str[cols].values,
            rowLabels=summary_str.index,
            # colLabels=[str(c) for c in cols],
            loc="center",
            cellLoc="center",
            rowLoc="left",
        )
        tbl.auto_set_font_size(False)
        tbl.set_fontsize(11)
        tbl.scale(1.0, 1.25)

        header_color = "#F0F0F0"
        zebra_a = "#FFFFFF"
        zebra_b = "#FAFAFA"

        for (r, c), cell in tbl.get_celld().items():
            cell.set_edgecolor("#B5B5B5")
            cell.set_linewidth(0.8)

            cell.set_facecolor(zebra_a if r % 2 == 1 else zebra_b)
            if c == -1:
                cell.set_text_props(ha="left", color=edge)

        plt.show()

        os.makedirs(os.path.dirname(savepath), exist_ok=True)
        fig.savefig(savepath, dpi=dpi, bbox_inches="tight")
        return fig

    @decorator_plot_function
    def plot_redispatch_paper(
            self,
            power: float = 0.4,
            hours_above: float = 1.0,
            savepath: str = "figures/redispatch.pdf",
            dpi: int = 300,
            colors: dict | None = None,
            **kwargs,
    ):
        redispatch_dict = super().get_plotting_data(data_name="electricity_transformer_loading")
        loading = pd.concat(redispatch_dict.values(), axis=1).ffill() / 100.0  # p.u.

        cols = [str(c) for c in loading.columns]
        loading.columns = cols

        if colors is None:
            colors = {c: "#DCE9F7" for c in cols}

        thr = 1.0 * hours_above  # 1.0 -> 100%, 1.2 -> 120%

        # Keep only excursions beyond threshold and subtract the threshold offset
        excess = loading.where((loading < -thr) | (loading > thr), 0.0)
        excess = excess.where(excess == 0.0, excess - np.sign(excess) * thr)

        # Convert to MW proxy and then to MWh
        excess_mw = excess * power

        dt_h = loading.index.to_series().diff().dt.total_seconds().bfill().to_numpy() / 3600.0
        excess_mwh = excess_mw.mul(dt_h, axis=0)

        # Summary per scenario
        summary_df = pd.DataFrame(
            {
                "Demand reduction": excess_mwh.clip(lower=0).sum(),
                "PV curtailment": excess_mwh.clip(upper=0).abs().sum(),
                "Total Redispatch": excess_mwh.abs().sum(),
            }
        ).T

        # Styling
        grid_c = "#C9C9C9"
        edge_c = "#2F2F2F"
        neg_hatch = "//"
        pos_alpha = 0.7
        neg_alpha = 0.45

        fig, ax = plt.subplots(figsize=(14, 10), layout="constrained")

        x = np.arange(len(cols))
        width = 0.62

        pos_vals = summary_df.loc["Demand reduction", cols].to_numpy(dtype=float)
        neg_vals = summary_df.loc["PV curtailment", cols].to_numpy(dtype=float)
        total_vals = summary_df.loc["Total Redispatch", cols].to_numpy(dtype=float)

        # Positive redispatch bars
        pos_bars = []
        for i, scenario in enumerate(cols):
            bar = ax.bar(
                x[i],
                pos_vals[i],
                width=width,
                color=colors.get(scenario, "#DCE9F7"),
                edgecolor=edge_c,
                linewidth=0.8,
                alpha=pos_alpha,
                label="Demand reduction" if i == 0 else None,
                zorder=3,
            )
            pos_bars.append(bar)

        # Negative redispatch stacked on top, same color but lighter + hatch
        neg_bars = []
        for i, scenario in enumerate(cols):
            bar = ax.bar(
                x[i],
                neg_vals[i],
                width=width,
                bottom=pos_vals[i],
                color=colors.get(scenario, "#DCE9F7"),
                edgecolor=edge_c,
                linewidth=0.8,
                alpha=neg_alpha,
                hatch=neg_hatch,
                label="PV curtailment" if i == 0 else None,
                zorder=3,
            )
            neg_bars.append(bar)

        ax.set_ylabel("Redispatch energy [MWh]", fontsize=14)
        ax.set_xticks(x)
        ax.set_xticklabels(cols, fontsize=14)
        ax.tick_params(axis='y', labelsize=14)

        ax.grid(True, axis="y", color=grid_c, linewidth=0.7, alpha=0.7, zorder=0)
        ax.grid(False, axis="x")
        ax.tick_params(axis="x", labelrotation=0)

        legend_handles = [
            Patch(
                facecolor="#B0B0B0",
                edgecolor=edge_c,
                linewidth=0.8,
                alpha=pos_alpha,
                label="Demand reduction",
            ),
            Patch(
                facecolor="#B0B0B0",
                edgecolor=edge_c,
                linewidth=0.8,
                alpha=neg_alpha,
                hatch=neg_hatch,
                label="PV curtailment",
            ),
        ]

        ax.legend(
            handles=legend_handles,
            loc="upper left",
            frameon=True,
            framealpha=0.95,
            edgecolor=edge_c,
            fontsize=14,
        )

        # Total labels on top
        heights = pos_vals + neg_vals
        y_offset = max(heights) * 0.015 if len(heights) and max(heights) > 0 else 0.5
        for i, (total, h) in enumerate(zip(total_vals, heights)):
            ax.text(
                x[i],
                h + y_offset,
                f"{total:.1f}" if total < 100 else f"{total:.0f}",
                ha="center",
                va="bottom",
                fontsize=14,
                color=edge_c,
            )

        os.makedirs(os.path.dirname(savepath), exist_ok=True)
        fig.savefig(savepath, dpi=dpi, bbox_inches="tight")
        plt.show()
        return fig

    @decorator_plot_function
    def plot_carbon_reduction(
            self,
            carbon_ts: pd.Series | pd.DataFrame,
            power: float = 0.4,
            unit: str = "total",
            savepath: str = "./figures/carbon_reduction.pdf",
            dpi: int = 300,
            colors: dict | None = None,
            **kwargs,
    ):
        power_dict = super().get_plotting_data(data_name="electricity_transformer_loading")
        power_data = pd.concat(power_dict.values(), axis=1)

        cols = [str(c) for c in power_data.columns]
        power_data.columns = cols

        if colors is None:
            colors = {c: "#DCE9F7" for c in cols}

        # Normalize carbon_ts to a Series
        if isinstance(carbon_ts, pd.DataFrame):
            if carbon_ts.shape[1] == 1:
                carbon_ts = carbon_ts.iloc[:, 0]
            else:
                raise ValueError(
                    "carbon_ts must be a pandas Series or a one-column DataFrame."
                )

        if not isinstance(carbon_ts, pd.Series):
            raise TypeError("carbon_ts must be a pandas Series or a one-column DataFrame.")

        carbon_ts = carbon_ts.copy()

        # Convert loading [%] to MW proxy
        power_data = power_data * power / 100.0

        # Convert to energy [MWh]
        time_diff_hours = power_data.index.to_series().diff().dt.total_seconds().bfill() / 3600.0
        energy = power_data.mul(time_diff_hours.to_numpy(), axis=0)

        # Align carbon time series to energy index if needed
        if not carbon_ts.index.equals(energy.index):
            carbon_ts = carbon_ts.reindex(energy.index)

        if carbon_ts.isna().any():
            if isinstance(carbon_ts.index, pd.DatetimeIndex):
                carbon_ts = carbon_ts.interpolate(method="time").bfill().ffill()
            else:
                carbon_ts = carbon_ts.interpolate().bfill().ffill()

        # Compute carbon emissions
        carbon = energy.mul(carbon_ts.to_numpy(), axis=0)

        if unit == "specific":
            carbon_total = carbon.sum() / energy.sum()
        else:
            carbon_total = carbon.sum() / 1000.0  # kg -> tons

        edge = "#2F2F2F"
        grid = "#C9C9C9"
        fontsize = kwargs.get("fontsize", 10)

        fig, ax = plt.subplots(figsize=kwargs.get("figsize", (10, 4)), layout="constrained")

        x = np.arange(len(cols))
        vals = carbon_total[cols].to_numpy(dtype=float)

        bars = ax.bar(
            x,
            vals,
            width=0.62,
            color=[colors.get(c, "#DCE9F7") for c in cols],
            edgecolor=edge,
            linewidth=0.8,
            alpha=0.7,
            zorder=3,
        )

        if unit == "specific":
            ax.set_ylabel("Net Carbon Intensity", fontsize=fontsize)
        else:
            ax.set_ylabel("Net Carbon Emissions [tons]", fontsize=fontsize)

        ax.set_xlabel("")
        ax.set_xticks(x)
        ax.set_xticklabels(cols, fontsize=fontsize)
        ax.tick_params(axis="y", labelsize=fontsize)

        ax.grid(True, axis="y", color=grid, linewidth=0.7, alpha=0.7, zorder=0)
        ax.grid(False, axis="x")
        ax.set_axisbelow(True)

        # Relative change vs design 1
        reference = vals[0] if len(vals) > 0 else np.nan
        y_offset = max(np.abs(vals)) * 0.015 if len(vals) > 0 else 0.0

        for i, value in enumerate(vals):
            if i == 0 or not np.isfinite(reference) or reference == 0:
                continue

            rel_change = (value / reference - 1.0) * 100.0
            label = f"{rel_change:+.1f}%"

            ax.text(
                x[i],
                value + y_offset,
                label,
                ha="center",
                va="bottom",
                fontsize=fontsize,
                color=edge,
            )

        os.makedirs(os.path.dirname(savepath), exist_ok=True)
        fig.savefig(savepath, dpi=dpi, bbox_inches="tight")
        plt.show()

        return fig

    @decorator_plot_function
    def plot_electricity_grid_topology(self, **kwargs):
        """
        Plot grid topology for all scenarios as interactive html file.

        Returns:
            dict: A dictionary with scenario names as keys and Plotly Figure objects as values.
        """
        result_figs = {}
        grid_topology = super().get_plotting_data(data_name='electricity_grid_topology')

        # Iterate through each scenario
        for scenario_name, scenario_path in self.path.items():
            ppnet = grid_topology[scenario_name]

            # Read line result data
            res_line = pd.read_csv(os.path.join(scenario_path, 'res_line.csv')).rename(
                columns={'Unnamed: 0': 'line'}).drop_duplicates(subset=['line', c.TC_TIMESTAMP], keep='last')

            # Update line metadata in the network
            for line_index in ppnet.line.index:
                line_loading = res_line[res_line['line'] == line_index]['loading_percent']
                ppnet.line.loc[line_index, 'average_loading_percent'] = line_loading.mean()
                ppnet.line.loc[line_index, 'overload_count'] = (line_loading > 100).sum()

            # Generate info functions for buses and lines
            info_bus = pd.Series(
                index=ppnet.bus.index,
                data=(
                        'Agents: ' + ppnet.bus['agent_description'] + '<br>' +
                        'Plants: ' + ppnet.bus['plant_description'] + '<br>' +
                        'Power: ' + ppnet.bus['power_description'].astype(str)
                )
            )

            info_line = pd.Series(
                index=ppnet.line.index,
                data=(
                        'ID: ' + ppnet.line.index.astype(str) + '<br>' +
                        'Average loading percent: ' + ppnet.line['average_loading_percent'].astype(str) + '<br>' +
                        'Overload count: ' + ppnet.line['overload_count'].astype(str)
                )
            )

            # Create traces for Plotly visualization
            line_trace = pplotly.create_line_trace(
                ppnet,
                width=1.7,
                cmap_vals=ppnet.line.average_loading_percent,
                cmap=True,
                cbar_title='Average loading percent (%)',
                infofunc=info_line,
                cmin=0,
                cmax=100
            )

            ext_grid_trace = pplotly.create_bus_trace(
                ppnet,
                ppnet.ext_grid.bus.values,
                patch_type="square",
                size=17
            )

            bus_trace = pplotly.create_bus_trace(
                ppnet,
                color='black',
                infofunc=info_bus,
                size=6
            )

            # Combine traces and draw the figure
            fig = pplotly.draw_traces(bus_trace + line_trace + ext_grid_trace, showlegend=False, auto_open=False)
            fig.show()

            # Store the figure in the results dictionary
            result_figs[scenario_name] = fig

        return result_figs
