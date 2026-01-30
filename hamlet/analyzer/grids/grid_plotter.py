from matplotlib.lines import Line2D
import matplotlib.pyplot as plt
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
    def plot_load_duration_curve(self, absolute: bool = False, power: int = 1, limit: int = None, max_loading: int = 100, **kwargs):
        """
        Plot load duration curves for all scenarios.

        Returns:
            dict: A dictionary with scenario names as keys and matplotlib Figure objects as values.
        """
        ldc_dict = super().get_plotting_data(data_name='electricity_transformer_loading')
        result_figs = {}

        # Combine transformer loading data from all scenarios
        ldc = pd.concat(ldc_dict.values(), axis=1)
        if absolute:
            ldc = ldc.abs().apply(lambda x: x.sort_values(ascending=False).values)
            print(f"Times per year with load above {max_loading}%: {(ldc > max_loading).sum().to_dict()}")
        else:
            ldc = ldc.apply(lambda x: x.sort_values(ascending=False).values)


        ldc *= power
        ldc.reset_index(drop=True, inplace=True)

        if limit:
            if limit > 0:
                ldc = ldc.head(limit)
            elif limit < 0:
                ldc = ldc.tail(-limit)

        # Create a single plot
        fig, ax = plt.subplots(figsize=(10, 6), layout="constrained")
        ylabel = 'Loading Percentage [%]' if power == 1 else f'Loading Percentage x {power} [%]'
        ldc.plot(
            ax=ax,
            xlabel='',
            ylabel=ylabel,
            title='Load Duration Curve',
            alpha=0.5,
        )

        # Tighten layout and display the plot
        fig.tight_layout()
        plt.show()

        return result_figs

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
            **kwargs,
    ):
        power_dict = super().get_plotting_data(data_name="electricity_transformer_loading")

        power_data = pd.concat(power_dict.values(), axis=1)
        if absolute:
            power_data = power_data.abs()
        power_data = power_data * power

        cols = list(power_data.columns)
        threshold = 100.0 * hours_above
        op_q = 1.0 - operational

        summary_df = pd.DataFrame(
            {
                "Peak Load [%]": power_data.max(),
                "Operational Load [%]": power_data.quantile(op_q),
                f"Time > {int(threshold)}% [%]": (power_data > threshold).sum() / power_data.shape[0] * 100,
            }
        ).T

        summary_int = summary_df.copy()
        summary_int.loc["Peak Load [%]"] = np.rint(summary_int.loc["Peak Load [%]"]).astype(int)
        summary_int.loc["Operational Load [%]"] = np.rint(summary_int.loc["Operational Load [%]"]).astype(int)
        summary_int.loc[f"Time > {int(threshold)}% [%]"] = summary_int.loc[f"Time > {int(threshold)}% [%]"].round(1)
        summary_str = summary_int.applymap(lambda v: f"{int(v)}")

        # Figure layout
        fig = plt.figure(figsize=(14, 7), layout="constrained")
        gs = fig.add_gridspec(nrows=2, ncols=1, height_ratios=[4.8, 1.4])

        ax = fig.add_subplot(gs[0])
        ax_tbl = fig.add_subplot(gs[1])
        ax_tbl.axis("off")

        # Boxplot style (neutral base + one accent)
        data = [power_data[c].dropna().to_numpy() for c in cols]
        box = ax.boxplot(
            data,
            labels=cols,
            patch_artist=True,
            widths=0.5,
            showfliers=True,
            whis=1.5,
        )

        # Colors (best practice: neutral, print friendly)
        box_face = "#DCE9F7"  # light desaturated blue
        edge = "#2F2F2F"  # near black
        whisk = "#6B6B6B"  # grey
        grid = "#C9C9C9"  # light grey
        accent = "#E69F00"  # orange (Okabe Ito palette)

        for b in box["boxes"]:
            b.set(facecolor=box_face, edgecolor=edge, linewidth=1.0)
        for m in box["medians"]:
            m.set(color=edge, linewidth=1.6)
        for w in box["whiskers"]:
            w.set(color=whisk, linewidth=1.0)
        for c in box["caps"]:
            c.set(color=whisk, linewidth=1.0)
        for f in box["fliers"]:
            f.set(marker="o", markersize=5, markerfacecolor="none", markeredgecolor="#4D4D4D", alpha=0.7)

        # Axes cleanup
        #ax.set_title("Transformer Power")
        ylabel = "Loading Percentage [%]" if power == 1 else f"Loading Percentage x {power} [%]"
        ax.set_ylabel(ylabel)

        ax.grid(True, axis="y", color=grid, linewidth=0.8, alpha=0.6)
        ax.grid(False, axis="x")

        #ax.spines["top"].set_visible(False)
        #ax.spines["right"].set_visible(False)

        # Reference line for threshold
        ax.axhline(threshold, linewidth=1.2, color="#8A8A8A", linestyle="--", zorder=0)

        # Operational load triangles aligned to box centers (1..n)
        x = np.arange(1, len(cols) + 1)
        y = summary_df.loc["Operational Load [%]", cols].to_numpy(dtype=float)
        ax.scatter(
            x,
            y,
            marker="^",
            s=55,
            facecolor=accent,
            edgecolor=edge,
            linewidth=0.8,
            zorder=5,
        )

        # Compact legend with proxy handles
        handles = [
            Line2D([0], [0], marker="^", linestyle="None", markerfacecolor=accent, markeredgecolor=edge, markersize=8,
                   label=f"Operational load (q={op_q:.2f})"),
            Line2D([0], [0], color="#8A8A8A", linestyle="--", linewidth=1.2, label=f"Threshold {int(threshold)}%"),
        ]
        ax.legend(handles=handles, loc="upper left", frameon=True, framealpha=0.95)

        # Table below with headers and subtle styling
        tbl = ax_tbl.table(
            cellText=summary_str[cols].values,
            rowLabels=summary_str.index,
            #colLabels=[str(c) for c in cols],
            loc="center",
            cellLoc="center",
            rowLoc="left",
        )
        tbl.auto_set_font_size(False)
        tbl.set_fontsize(9)
        tbl.scale(1.0, 1.25)

        # Style table cells
        header_color = "#F0F0F0"
        zebra_a = "#FFFFFF"
        zebra_b = "#FAFAFA"

        for (r, c), cell in tbl.get_celld().items():
            cell.set_edgecolor("#B5B5B5")
            cell.set_linewidth(0.8)

            # Header row is r == 0 when using colLabels
            cell.set_facecolor(zebra_a if r % 2 == 1 else zebra_b)

            # Row label column has c == -1
            if c == -1:
                cell.set_text_props(ha="left", color=edge)

        plt.show()
        # Check if path exists
        os.makedirs(os.path.dirname(savepath), exist_ok=True)
        fig.savefig(savepath, dpi=dpi)
        return fig

    @decorator_plot_function
    def plot_redispatch_paper(self, power: float = 0.4, savepath: str = "figures/redispatch.pdf", dpi: int = 300, **kwargs):
        redispatch_dict = super().get_plotting_data(data_name="electricity_transformer_loading")

        redispatch = pd.concat(redispatch_dict.values(), axis=1).ffill() / 100

        # Take out all values that are below -1 and 1
        redispatch = redispatch[(redispatch < -1) | (redispatch > 1)].fillna(0)
        redispatch[redispatch > 1] -= 1
        redispatch[redispatch < -1] += 1

        redispatch *= 0.4 # MW per % loading

        # Convert to energy
        time_diff_hours = redispatch.index.to_series().diff().dt.total_seconds().bfill() / 3600.0
        redispatch = redispatch.mul(time_diff_hours.values, axis=0)  # MWh

        # Compute redispatch summary
        summary_df = pd.DataFrame({
            "Positive Redispatch [MWh]": redispatch.clip(lower=0).sum(),
            "Negative Redispatch [MWh]": redispatch.clip(upper=0).abs().sum(),
            "Total Redispatch [MWh]": redispatch.abs().sum(),
        }).T

        # Plot
        fig, ax = plt.subplots(figsize=(10, 6), layout="constrained")
        summary_df.iloc[:2].T.plot.bar(
            ax=ax,
            ylabel='Redispatch Energy [MWh]',
            title='Positive and Negative Redispatch Energy per Scenario',
            alpha=0.7,
            stacked=True,
        )
        # Add total redispatch values on top of bars
        for i, scenario in enumerate(summary_df.columns):
            total = summary_df.loc["Total Redispatch [MWh]", scenario]
            ax.text(i, summary_df.iloc[:2][scenario].sum() + 0.02 * summary_df.iloc[:2][scenario].sum(),
                    f"{total:.1f}", ha='center', va='bottom', fontsize=9)

        plt.legend(loc='upper left', frameon=True)

        plt.show()
        # Check if path exists
        os.makedirs(os.path.dirname(savepath), exist_ok=True)
        fig.savefig(savepath, dpi=dpi)
        return fig

    @decorator_plot_function
    def plot_redispatch_paper(
            self,
            power: float = 0.4,
            operational: float = 0.15,  # unused here, keep if your decorator expects it
            hours_above: float = 1.0,
            savepath: str = "figures/redispatch.pdf",
            dpi: int = 300,
            **kwargs,
    ):
        # If this is derived from transformer loading, keep it; otherwise replace data_name accordingly.
        redispatch_dict = super().get_plotting_data(data_name="electricity_transformer_loading")
        loading = pd.concat(redispatch_dict.values(), axis=1).ffill() / 100.0  # p.u.

        thr = 1.0 * hours_above  # 1.0 -> 100% loading, 1.2 -> 120%
        # Only keep excursions beyond +/-thr, then remove the threshold offset
        excess = loading.where((loading < -thr) | (loading > thr), 0.0)
        excess = excess.where(excess == 0.0, excess - np.sign(excess) * thr)

        # Convert to MW proxy and then to MWh
        excess_mw = excess * power
        dt_h = loading.index.to_series().diff().dt.total_seconds().bfill().to_numpy() / 3600.0
        excess_mwh = excess_mw.mul(dt_h, axis=0)

        # Summary per scenario
        summary_df = pd.DataFrame({
            "Positive Redispatch": excess_mwh.clip(lower=0).sum(),
            "Negative Redispatch": excess_mwh.clip(upper=0).abs().sum(),
            "Total Redispatch": excess_mwh.abs().sum(),
        }).T

        # --- Styling knobs (paper-like) ---
        c_pos = "#0072B2"  # Okabe-Ito blue
        c_neg = "#E69F00"  # Okabe-Ito orange
        grid_c = "#C9C9C9"
        edge_c = "#2F2F2F"

        fig, ax = plt.subplots(figsize=(14, 7), layout="constrained")

        # Stacked bars (keep as requested), but no alpha and controlled colors
        plot_data = summary_df.loc[["Positive Redispatch", "Negative Redispatch"]].T
        plot_data.plot.bar(
            ax=ax,
            stacked=True,
            width=0.62,
            color=[c_pos, c_neg],
            edgecolor="none",
        )

        # Labels: avoid big title if your PDF is minimal; keep it short if needed
        ax.set_title("")  # or "Redispatch energy" if you want a title
        #ax.set_xlabel("Market design")
        ax.set_ylabel("Redispatch energy")

        # Clean axes
        ax.grid(True, axis="y", color=grid_c, linewidth=0.8, alpha=0.45)
        ax.grid(False, axis="x")
        #ax.spines["top"].set_visible(False)
        #ax.spines["right"].set_visible(False)

        # Reduce tick label clutter
        ax.tick_params(axis="x", labelrotation=0)
        ax.tick_params(axis="y")

        # Legend (tight, PDF-like)
        ax.legend(loc="upper left", frameon=True, framealpha=0.95, edgecolor=edge_c)

        # Total labels on top of stacked bars (rounded like paper)
        totals = summary_df.loc["Total Redispatch"].to_numpy(dtype=float)
        heights = plot_data.sum(axis=1).to_numpy(dtype=float)
        for i, (total, h) in enumerate(zip(totals, heights)):
            ax.text(
                i,
                h + max(heights) * 0.015,
                f"{total:.1f}" if total < 100 else f"{total:.0f}",
                ha="center",
                va="bottom",
                fontsize=9,
                color=edge_c,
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
