import os
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt


def plot_kpi_comparison(
        kpi_data: pd.DataFrame | str,
        savepath: str = "./figures/kpi_comparison.pdf",
        dpi: int = 300,
        colors: dict | None = None,
        normalize: bool = True,
        fill: bool = False,
        fill_alpha: float = 0.05,
        linewidth: float = 2.2,
        dimension_order: list[str] | None = None,
        figsize: tuple[float, float] = (8.4, 6.8),
        fontsize: int = 11,
        legend_ncol: int = 4,
):
    edge = "#2F2F2F"
    grid = "#C9C9C9"
    fallback_color = "#808080"

    if dimension_order is None:
        dimension_order = ["Technical", "Economic", "Social", "Environmental"]

    if isinstance(kpi_data, str):
        df = pd.read_csv(kpi_data, index_col="KPI")
    elif isinstance(kpi_data, pd.DataFrame):
        df = kpi_data.copy()
    else:
        raise TypeError("kpi_data must be a pandas DataFrame or a CSV path.")

    df.index = df.index.astype(str)
    df.columns = [str(c) for c in df.columns]

    missing_dims = [d for d in dimension_order if d not in df.index]
    if missing_dims:
        raise ValueError(f"Missing KPI dimensions in input data: {missing_dims}")

    df = df.loc[dimension_order]

    if colors is None:
        colors = {c: fallback_color for c in df.columns}

    if normalize:
        norm_df = df.astype(float).copy()
        for idx in norm_df.index:
            values = norm_df.loc[idx].astype(float)
            v_min = values.min()
            v_max = values.max()
            if np.isclose(v_max, v_min):
                norm_df.loc[idx] = 1.0
            else:
                norm_df.loc[idx] = (v_max - values) / (v_max - v_min)
    else:
        norm_df = df.astype(float).copy()

    labels = norm_df.index.tolist()
    num_vars = len(labels)

    angles = np.linspace(0, 2 * np.pi, num_vars, endpoint=False).tolist()
    angles += angles[:1]

    fig, ax = plt.subplots(figsize=figsize, subplot_kw=dict(polar=True), layout="constrained")

    ax.set_theta_offset(np.pi / 2)
    ax.set_theta_direction(-1)
    ax.set_ylim(0, 1)

    # grid only, no radial labels
    ax.set_yticks([0.25, 0.5, 0.75, 1.0])
    ax.set_yticklabels([])
    ax.grid(True, linestyle="--", linewidth=0.8, color=grid, alpha=0.7)
    ax.spines["polar"].set_color(grid)
    ax.spines["polar"].set_linewidth(0.8)

    # hide default angular labels
    ax.set_xticks(angles[:-1])
    ax.set_xticklabels([])

    # manual labels with white background for readability
    label_positions = {
        "Technical": (angles[0], 1.05),
        "Economic": (angles[1], 1.05),
        "Social": (angles[2], 1.05),
        "Environmental": (angles[3], 1.05),
    }

    label_align = {
        "Technical": ("center", "center"),
        "Economic": ("left", "center"),
        "Social": ("center", "center"),
        "Environmental": ("right", "center"),
    }

    for label in labels:
        angle, radius = label_positions[label]
        ha, va = label_align[label]
        ax.text(
            angle,
            radius,
            label,
            fontsize=fontsize,
            ha=ha,
            va=va,
            color=edge,
            clip_on=False,
            bbox=dict(facecolor="white", edgecolor="none", alpha=0.85, pad=0.8),
        )

    # plot only colored lines, no fills, no extra line styles
    for design in norm_df.columns:
        values = norm_df[design].tolist()
        values += values[:1]

        ax.plot(
            angles,
            values,
            linewidth=linewidth,
            color=colors.get(str(design), fallback_color),
            label=str(design),
            alpha=0.95,
        )


        if fill:
            ax.fill(
                angles,
                values,
                color=colors.get(str(design), fallback_color),
                alpha=fill_alpha,
            )

    # legend below the chart (reordered so entries read row-wise, left-to-right)
    handles, labels = ax.get_legend_handles_labels()
    flip = lambda seq: [x for i in range(legend_ncol) for x in seq[i::legend_ncol]]
    legend = ax.legend(
        flip(handles), flip(labels),
        loc="upper center",
        bbox_to_anchor=(0.5, -0.08),
        ncol=legend_ncol,
        frameon=True,
        framealpha=0.95,
        edgecolor=edge,
        fontsize=fontsize,
        columnspacing=1.4,
        handlelength=2.8,
    )

    for line in legend.get_lines():
        line.set_linewidth(linewidth + 0.2)

    os.makedirs(os.path.dirname(savepath), exist_ok=True)
    fig.savefig(savepath, dpi=dpi, bbox_inches="tight")
    plt.show()

    return fig


def main() -> None:
    kpi_df = pd.read_csv("kpi.csv", index_col="KPI")

    colors = {
        "1": "#6929C4",
        "2": "#1192E8",
        "3": "#005D5D",
        "4": "#9F1853",
        "5": "#FA4D56",
        "6": "#570408",
        "7": "#198038",
        "8": "#002D9C",
    }

    fig = plot_kpi_comparison(
        kpi_data=kpi_df,
        colors=colors,
        fill=False,
    )


if __name__ == '__main__':
    main()
