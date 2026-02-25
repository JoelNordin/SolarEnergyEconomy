import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import numpy as np
import os

# --- CONFIGURATION ---
MASTER_DATA_FILE = 'master_data.csv'

SOLAR_SYSTEM_COST_SEK = 143000  # Your Break-Even Target

def plot_interactive_resolution_chart(df):
    """
    Generates a Master Dashboard with bottom controls to switch resolutions.
    Uses a HYBRID rendering engine:
    - SVG (go.Scatter) for Energy lines to preserve the range slider mini-map.
    - WebGL (go.Scattergl) for Financials & Anchors to optimize performance.
    """
    print("🎨 Generating Multi-Resolution Dashboard (Hybrid SVG/WebGL)...")

    df = df.sort_values('Timestamp').set_index('Timestamp')

    agg_rules = {
        'production_kwh': 'sum',
        'household_usage_kwh': 'sum',
        'self_consumed_kwh': 'sum',
        'imported_kwh': 'sum',
        'exported_kwh': 'sum',
        'hourly_savings_sek': 'sum',
        'hourly_export_income_sek': 'sum',
        'tax_reduction_benefit_sek': 'sum',
        'total_benefit_sek': 'sum',  # <--- ADDED: Need this to calculate cumulative ROI
        'spot_ore_kwh': 'mean'
    }

    dfs = {
        'Hourly': df.reset_index(),
        'Daily': df.resample('D').agg(agg_rules).reset_index(),
        'Monthly': df.resample('ME').agg(agg_rules).reset_index(),
        'Yearly': df.resample('YE').agg(agg_rules).reset_index()
    }

    # --- PRE-CALCULATE ROI COLUMNS ---
    for res, data in dfs.items():
        # 1. Calculate the running total of all benefits
        data['cumulative_roi'] = data['total_benefit_sek'].cumsum()
        # 2. Create a constant line for the target cost
        data['break_even_target'] = SOLAR_SYSTEM_COST_SEK

    fig = make_subplots(specs=[[{"secondary_y": True}]])

    traces_by_res = {}
    current_trace_index = 0

    metrics_config = [
        # (Column, Name, Color, Fill?, Dash?, SecondaryAxis?, VisibleDefault?, GroupName)
        # --- ENERGY BLOCK ---
        ('household_usage_kwh', 'Total Consumption', 'red', None, None, False, True, 'Energy Flow'),
        ('production_kwh', 'Production', 'blue', None, None, False, True, 'Energy Flow'), #'tozeroy'
        ('self_consumed_kwh', 'Production Usage', 'orange', None, None, False, True, 'Energy Flow'),
        ('imported_kwh', 'Imported', 'sienna', None, None, False, True, 'Energy Flow'),
        ('exported_kwh', 'Exported', 'olive', None, None, False, True, 'Energy Flow'),

        # --- FINANCIAL BLOCK ---
        ('spot_ore_kwh', 'Spot Price', 'black', None, 'dot', True, True, 'Financials'),
        ('hourly_savings_sek', 'Savings from Production Usage (SEK)', 'purple', None, None, True, True, 'Financials'),
        ('hourly_export_income_sek', 'Income From Sold Energy(SEK)', 'green', None, None, True, True, 'Financials'),
        ('tax_reduction_benefit_sek', 'Tax Reduction Benefit (SEK)', 'magenta', None, None, True, 'legendonly',
         'Financials'),

        # --- ROI BLOCK ---
        ('cumulative_roi', 'Accumulated ROI (Gold)', 'gold', None, None, True, 'legendonly', 'ROI Tracker'),
        ('break_even_target', 'Break-Even Target (Red)', 'red', None, 'dash', True, 'legendonly', 'ROI Tracker'),
    ]

    # These columns will be drawn with SVG so they show up in the bottom mini-map
    svg_columns = [
#                   'household_usage_kwh',
#                   'production_kwh',
#                   'self_consumed_kwh',
                   'imported_kwh',
                   'exported_kwh',
#                   'spot_ore_kwh',
#                   'hourly_savings_sek',
#                   'hourly_export_income_sek',
#                   'tax_reduction_benefit_sek'
                   ]

    # --- ADD TRACES PER RESOLUTION ---
    for res_name, data in dfs.items():
        traces_by_res[res_name] = {'anchors': [], 'data': []}
        is_res_visible = (res_name == 'Hourly')

        # 1. INVISIBLE ANCHOR LOGIC
        energy_cols = ['household_usage_kwh', 'production_kwh', 'self_consumed_kwh', 'imported_kwh', 'exported_kwh']
        e_max = max(data[energy_cols].max().max(), 0.001)
        e_min = min(data[energy_cols].min().min(), 0)

        spot_sek = data['spot_ore_kwh'] / 100

        # Include ROI columns in the scaling calculation so the axis adapts when toggled!
        financial_cols = [
            'hourly_savings_sek', 'hourly_export_income_sek',
            'tax_reduction_benefit_sek' #, 'cumulative_roi', 'break_even_target'
        ]

        # We only check max/min of cols that exist in the dataframe
        f_vals = []
        for c in financial_cols:
            if c in data.columns:
                f_vals.append(data[c].max())
                f_vals.append(data[c].min())

        f_max = max(max(f_vals), spot_sek.max(), 0.001)
        f_min = min(min(f_vals), spot_sek.min(), 0)


#        f_max = max(data['hourly_savings_sek'].max(), data['hourly_export_income_sek'].max(),
#                    data['tax_reduction_benefit_sek'].max(), spot_sek.max(), 0.001)
#        f_min = min(data['hourly_savings_sek'].min(), data['hourly_export_income_sek'].min(),
#                    data['tax_reduction_benefit_sek'].min(), spot_sek.min(), 0)

        e_ratio = abs(e_min) / e_max
        f_ratio = abs(f_min) / f_max
        target_ratio = max(e_ratio, f_ratio)

        padded_e_max = e_max * 1.05
        new_e_min = -(padded_e_max * target_ratio)
        padded_f_max = f_max * 1.05
        new_f_min = -(padded_f_max * target_ratio)

        anchor_configs = [
            (new_e_min, False), (padded_e_max, False),
            (new_f_min, True), (padded_f_max, True)
        ]

        for val, is_sec in anchor_configs:
            # Anchors stay WebGL (Scattergl) because they don't need to be in the minimap
            fig.add_trace(go.Scattergl(
                x=[data['Timestamp'].min(), data['Timestamp'].max()],
                y=[val, val],
                mode='lines',
                line=dict(color='rgba(0,0,0,0)'),
                showlegend=False, hoverinfo='skip',
                visible=is_res_visible
            ), secondary_y=is_sec)

            traces_by_res[res_name]['anchors'].append(current_trace_index)
            current_trace_index += 1

        # 2. VISIBLE DATA LOGIC
        for col, name, color, fill, dash, is_sec, vis_default, group_name in metrics_config: #ROI added "group_name"
            y_val = data[col]
            if 'spot' in col: y_val = y_val / 100

            visible_status = vis_default if is_res_visible else False

             # HYBRID DECISION LOGIC
            trace_kwargs = dict(
                x=data['Timestamp'],
                y=y_val,
                name=name,
#                legendgroup=name, #LegendGroups removed this
                legendgroup=group_name,  # <--- Groups them together visually
                legendgrouptitle_text=group_name,  # <--- Creates the BOLD HEADER text
                showlegend=is_res_visible,
                mode='lines',
                line=dict(color=color, width=1.5, dash=dash),
                fill=fill if fill else None,
                visible=visible_status,
                hovertemplate='%{y:.2f}'
            )

            if col in svg_columns:
                TraceEngine = go.Scatter  # Standard SVG for Minimap
                if fill:
                    trace_kwargs['stackgroup'] = 'one'  # Only add to SVG!
            else:
                TraceEngine = go.Scattergl  # WebGL for high performance

            # **trace_kwargs unpacks the dictionary into arguments
            fig.add_trace(TraceEngine(**trace_kwargs), secondary_y=is_sec)

            traces_by_res[res_name]['data'].append(current_trace_index)
            current_trace_index += 1

    # --- CREATE BUTTONS ---
    buttons = []
    resolutions = ['Hourly', 'Daily', 'Monthly', 'Yearly']
    total_traces = current_trace_index

    for res in resolutions:
        vis_array = [False] * total_traces
        legend_array = [False] * total_traces

        for idx in traces_by_res[res]['anchors']:
            vis_array[idx] = True
            legend_array[idx] = False

        for i, idx in enumerate(traces_by_res[res]['data']):
            vis_array[idx] = metrics_config[i][6]
            legend_array[idx] = True

        buttons.append(dict(
            label=res,
            method="update",
            args=[
                {"visible": vis_array, "showlegend": legend_array},
                {"title.text": f"Energy & Financial Flow ({res} View)"}
            ]
        ))

    # --- BUILD LAYOUT ---
    # fig.update_layout(
    #     title=dict(text="Energy & Financial Flow (Hourly View)", font=dict(size=24)),
    #     hovermode="x unified",
    #     height=750,
    #     legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
    #     updatemenus=[dict(
    #         type="buttons", direction="right", buttons=buttons,
    #         pad={"r": 10, "t": 10}, showactive=True, x=0.5, xanchor="center", y=-0.4, yanchor="top"
    #     )],
    #     xaxis=dict(
    #         rangeslider=dict(visible=True),
    #         type="date",
    #         rangeselector=dict(
    #             buttons=list([
    #                 dict(count=7, label="1w", step="day", stepmode="backward"),
    #                 dict(count=1, label="1m", step="month", stepmode="backward"),
    #                 dict(count=6, label="6m", step="month", stepmode="backward"),
    #                 dict(count=1, label="YTD", step="year", stepmode="todate"),
    #                 dict(count=1, label="1y", step="year", stepmode="backward"),
    #                 dict(step="all")
    #             ])
    #         )
    #     )
    # )

        # --- BUILD LAYOUT (POLISHED UI) ---
        fig.update_layout(
            # 1. Clean, Centered Title with extra space
            title=dict(
                text="Energy & Financial Flow (Hourly View)",
                font=dict(size=24, family="Arial", color="#333"),
                y=0.98,  # Push to very top
                x=0.5,  # Center align
                xanchor='center',
                yanchor='top'
            ),
            hovermode="x unified",
            height=1000,  # Increased height to give buttons breathing room

            # 2. Margins: Add padding to prevent cutoff
            margin=dict(t=300, b=150, l=60, r=60),  # t=100 gives room for Title + Legend

            # 3. Legend: Clean horizontal bar above the graph
            legend=dict(
                groupclick="toggleitem",  # <--- CRITICAL: Clicking title DOES NOT toggle all items!
                orientation="h",
                yanchor="bottom", y=1.2, #1.02
                xanchor="center", x=0.5,
                tracegroupgap=15,  # <--- Adds extra space between the blocks
                bgcolor="rgba(255,255,255,0.8)",
                bordercolor="#E2E2E2",
                borderwidth=3
            ),

            # 4. Resolution Buttons (The "Toolbar" at the bottom)
            updatemenus=[dict(
                type="buttons",
                direction="left",  # Horizontal layout
                buttons=buttons,
                showactive=True,
                x=0.5, xanchor="center",
                y=-0.15, yanchor="top",  # Moved up closer to X-axis
                pad={"r": 10, "t": 10},
                bgcolor="#f8f9fa",  # Light grey background
                bordercolor="#dee2e6",  # Subtle border
                borderwidth=1,
                font=dict(color="#495057")
            )],

            # 5. X-Axis & Date Range Buttons (Top Left)
            xaxis=dict(
                rangeslider=dict(visible=True, thickness=0.07),  # Thinner slider #0.05
                type="date",
                rangeselector=dict(
                    # Move these buttons explicitly to avoid title overlap
                    x=0, xanchor="left",
                    y=1.05, yanchor="bottom", #1.05
                    bgcolor="#f8f9fa",
                    activecolor="#e2e6ea",  # Darker grey when active
                    font=dict(color="#333"),
                    buttons=list([
                        dict(count=7, label="1w", step="day", stepmode="backward"),
                        dict(count=1, label="1m", step="month", stepmode="backward"),
                        dict(count=6, label="6m", step="month", stepmode="backward"),
                        dict(count=1, label="YTD", step="year", stepmode="todate"),
                        dict(count=1, label="1y", step="year", stepmode="backward"),
                        dict(step="all", label="All Data")
                    ])
                )
            )
        )

    fig.update_yaxes(title_text="Energy (kWh)", secondary_y=False)
    fig.update_yaxes(title_text="Currency (SEK)", secondary_y=True)

    fig.show()
    fig.write_html("energy_dashboard.html")


if __name__ == "__main__":
    print("--- 🚀 Launching Interactive Dashboard ---")

    if os.path.exists(MASTER_DATA_FILE):
        try:
            master_df = pd.read_csv(MASTER_DATA_FILE)
            master_df['Timestamp'] = pd.to_datetime(master_df['Timestamp'], format='mixed')
            plot_interactive_resolution_chart(master_df)
        except Exception as e:
            print(f"❌ Error: {e}")
    else:
        print(f"❌ '{MASTER_DATA_FILE}' not found. Please run main.py first.")