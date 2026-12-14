import json
import sys
from pathlib import Path
import pandas as pd
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter
from openpyxl.formatting.rule import ColorScaleRule
from openpyxl.chart import BarChart, Reference


def parse_event_csv(csv_path: str) -> pd.DataFrame:
    """Reads the raw event log CSV and flattens nested JSON fields."""
    df_raw = pd.read_csv(csv_path)
    rows = []

    for _, row in df_raw.iterrows():
        d = {}
        if pd.notna(row.get("details")):
            try:
                d = json.loads(row["details"])
            except Exception:
                d = {}

        ex_id = row["exercise_id"] if pd.notna(row.get("exercise_id")) else d.get("exercise_id")
        run_num = row["run_number"] if pd.notna(row.get("run_number")) else d.get("run_number")
        code_works = d.get("code_works")
        confidence = d.get("confidence")
        belief_text = d.get("belief_text")
        solution_correct = d.get("solution_correct")
        sub_code = row["submitted_code"] if pd.notna(row.get("submitted_code")) else d.get("submitted_code")
        comp_code = d.get("compiled_code")

        question = d.get("question")
        transcription = row["transcription"] if pd.notna(row.get("transcription")) else d.get("transcription")

        vad = d.get("silero_vad") if isinstance(d.get("silero_vad"), dict) else {}
        analysis = d.get("analysis") if isinstance(d.get("analysis"), dict) else {}

        cls_val = (
            row["aelaectra_classification"]
            if pd.notna(row.get("aelaectra_classification"))
            else (d.get("classification") or analysis.get("classification"))
        )
        cls_conf = (
            row["aelaectra_confidence"]
            if pd.notna(row.get("aelaectra_confidence"))
            else analysis.get("confidence")
        )

        scores = {}
        if pd.notna(row.get("aelaectra_scores")):
            try:
                scores = json.loads(row["aelaectra_scores"])
            except Exception:
                scores = {}
        elif isinstance(analysis.get("model_outputs"), dict):
            scores = analysis.get("model_outputs", {}).get("aelaectra", {}).get("scores", {})

        disf = analysis.get("disfluency_counts") if isinstance(analysis.get("disfluency_counts"), dict) else {}
        mow_fillers = row["mow_filled_pauses"] if pd.notna(row.get("mow_filled_pauses")) else disf.get("filled_pauses")
        mow_reps = row["mow_repetitions"] if pd.notna(row.get("mow_repetitions")) else disf.get("repetitions")
        mow_revs = row["mow_revisions"] if pd.notna(row.get("mow_revisions")) else disf.get("revisions")
        mow_partials = row["mow_partial_words"] if pd.notna(row.get("mow_partial_words")) else disf.get("partial_words")
        weighted_support = (
            row["weighted_support_score"]
            if pd.notna(row.get("weighted_support_score"))
            else d.get("weighted_support_score")
        )

        rows.append({
            "event_id": int(row["event_id"]),
            "user_id": str(row["user_id"]),
            "condition_id": int(row["condition_id"]),
            "condition_label": str(row["condition_label"]),
            "event_type": str(row["event_type"]),
            "exercise_id": ex_id,
            "created_at": str(row["created_at"]),
            "started_at": str(row["started_at"]) if pd.notna(row.get("started_at")) else None,
            "completed": row["completed"] if pd.notna(row.get("completed")) else None,
            "completed_at": str(row["completed_at"]) if pd.notna(row.get("completed_at")) else None,
            "duration_seconds": float(row["duration_seconds"]) if pd.notna(row.get("duration_seconds")) else None,
            "run_number": int(run_num) if pd.notna(run_num) else None,
            "code_works": bool(code_works) if code_works is not None else None,
            "confidence_pct": float(confidence) if confidence is not None else None,
            "solution_correct": bool(solution_correct) if solution_correct is not None else None,
            "belief_text": belief_text,
            "question": question,
            "transcription": transcription,
            "aelaectra_classification": cls_val,
            "aelaectra_confidence": float(cls_conf) if pd.notna(cls_conf) else None,
            "score_correct": scores.get("correct"),
            "score_partial": scores.get("partial"),
            "score_misconception": scores.get("misconception"),
            "score_unclear": scores.get("unclear"),
            "score_irrelevant": scores.get("irrelevant"),
            "conceptual_support": analysis.get("conceptual_support"),
            "mow_fluent": disf.get("fluent"),
            "mow_filled_pauses": int(mow_fillers) if pd.notna(mow_fillers) else None,
            "mow_repetitions": int(mow_reps) if pd.notna(mow_reps) else None,
            "mow_revisions": int(mow_revs) if pd.notna(mow_revs) else None,
            "mow_partial_words": int(mow_partials) if pd.notna(mow_partials) else None,
            "disfluency_rate": analysis.get("disfluency_rate"),
            "weighted_support_score": float(weighted_support) if pd.notna(weighted_support) else None,
            "vad_speech_segments": vad.get("speech_segments"),
            "vad_pauses_count": vad.get("pauses_count"),
            "vad_total_speech_sec": vad.get("total_speech_duration"),
            "submitted_code": sub_code,
            "compiled_code": comp_code,
        })

    return pd.DataFrame(rows)


def build_participant_wide_table(master_df: pd.DataFrame):
    """
    Creates one row per participant (user_id) with metrics split into separate
    grouped columns for EACH condition_label (e.g., Label A, Label B, Label C...).
    """
    df = master_df.copy()
    df["created_dt"] = pd.to_datetime(df["created_at"])

    labels = sorted(df["condition_label"].dropna().unique().tolist())
    users = sorted(
        df["user_id"].dropna().unique().tolist(),
        key=lambda x: (0, x) if x.lower() == "pilot" else (1, x),
    )

    metric_names = [
        "Session_Min",
        "Total_Events",
        "Questions",
        "Hviske_Logs",
        "Code_Runs",
        "Working_Runs",
        "Compile_Rate",
        "Verified_Events",
        "Unique_Ex_Solved",
        "Mean_Confidence_Pct",
        "Mean_Weighted_Support",
    ]

    wide_rows = []
    for uid in users:
        u_df = df[df["user_id"] == uid]
        row_dict = {"user_id": uid}

        # Overall participant totals across all labels
        row_dict["Overall_Total_Events"] = int(len(u_df))
        row_dict["Overall_Questions"] = int((u_df["event_type"] == "question_submitted").sum())
        row_dict["Overall_Code_Runs"] = int((u_df["event_type"] == "run_code").sum())
        row_dict["Overall_Working_Runs"] = int(
            ((u_df["event_type"] == "run_code") & (u_df["code_works"] == True)).sum()
        )
        row_dict["Overall_Unique_Ex_Solved"] = int(
            u_df[u_df["event_type"] == "exercise_solution_verified"]["exercise_id"].nunique()
        )

        # Split columns per condition_label
        for lbl in labels:
            grp = u_df[u_df["condition_label"] == lbl]
            prefix = f"Label_{lbl}"
            if grp.empty:
                for m_name in metric_names:
                    row_dict[f"{prefix}_{m_name}"] = None
            else:
                dur_min = round((grp["created_dt"].max() - grp["created_dt"].min()).total_seconds() / 60.0, 2)
                runs_grp = grp[grp["event_type"] == "run_code"]
                total_runs = int(len(runs_grp))
                work_runs = int((runs_grp["code_works"] == True).sum())
                compile_rate = (work_runs / total_runs) if total_runs > 0 else None
                ver_grp = grp[grp["event_type"] == "exercise_solution_verified"]
                hv_grp = grp[grp["event_type"] == "hviske_analysis"]

                row_dict[f"{prefix}_Session_Min"] = dur_min
                row_dict[f"{prefix}_Total_Events"] = int(len(grp))
                row_dict[f"{prefix}_Questions"] = int((grp["event_type"] == "question_submitted").sum())
                row_dict[f"{prefix}_Hviske_Logs"] = int(len(hv_grp))
                row_dict[f"{prefix}_Code_Runs"] = total_runs
                row_dict[f"{prefix}_Working_Runs"] = work_runs
                row_dict[f"{prefix}_Compile_Rate"] = compile_rate
                row_dict[f"{prefix}_Verified_Events"] = int(len(ver_grp))
                row_dict[f"{prefix}_Unique_Ex_Solved"] = int(ver_grp["exercise_id"].nunique())
                row_dict[f"{prefix}_Mean_Confidence_Pct"] = (
                    round(runs_grp["confidence_pct"].mean(), 1) if total_runs > 0 else None
                )
                row_dict[f"{prefix}_Mean_Weighted_Support"] = (
                    round(hv_grp["weighted_support_score"].mean(), 3) if len(hv_grp) > 0 else None
                )

        wide_rows.append(row_dict)

    return pd.DataFrame(wide_rows), labels, metric_names


def export_to_excel(csv_path: str, xlsx_path: str):
    master_df = parse_event_csv(csv_path)
    wide_df, labels, metric_names = build_participant_wide_table(master_df)

    wb = openpyxl.Workbook()

    NAVY_FILL = PatternFill(start_color="1F3A52", end_color="1F3A52", fill_type="solid")
    GROUP_PALETTE = [
        PatternFill(start_color="2B547E", end_color="2B547E", fill_type="solid"),
        PatternFill(start_color="2E6F65", end_color="2E6F65", fill_type="solid"),
        PatternFill(start_color="5B4B8A", end_color="5B4B8A", fill_type="solid"),
        PatternFill(start_color="7A5230", end_color="7A5230", fill_type="solid"),
    ]
    ZEBRA_FILL = PatternFill(start_color="F4F7FA", end_color="F4F7FA", fill_type="solid")
    WHITE_FILL = PatternFill(start_color="FFFFFF", end_color="FFFFFF", fill_type="solid")
    TOTAL_FILL = PatternFill(start_color="E3ECF3", end_color="E3ECF3", fill_type="solid")

    FONT_TITLE = Font(name="Calibri", size=14, bold=True, color="1F3A52")
    FONT_HDR = Font(name="Calibri", size=10, bold=True, color="FFFFFF")
    FONT_REG = Font(name="Calibri", size=10, color="1E293B")
    FONT_BOLD = Font(name="Calibri", size=10, bold=True, color="1E293B")

    THIN_SIDE = Side(border_style="thin", color="D1D9E0")
    MED_NAVY = Side(border_style="medium", color="1F3A52")
    BORDER_CELL = Border(left=THIN_SIDE, right=THIN_SIDE, top=THIN_SIDE, bottom=THIN_SIDE)
    BORDER_TOTAL = Border(top=MED_NAVY, bottom=MED_NAVY, left=THIN_SIDE, right=THIN_SIDE)

    # =========================================================================
    # TAB 1: Participant_By_Label (Wide Table Split into Columns per Label)
    # =========================================================================
    ws_wide = wb.active
    ws_wide.title = "Participant_By_Label"

    ws_wide["A1"] = "Participant Performance Breakdown — Split into Columns by Condition Label"
    ws_wide["A1"].font = FONT_TITLE
    ws_wide.row_dimensions[1].height = 26

    overall_cols = [
        "user_id",
        "Overall_Total_Events",
        "Overall_Questions",
        "Overall_Code_Runs",
        "Overall_Working_Runs",
        "Overall_Unique_Ex_Solved",
    ]
    clean_metric_labels = {
        "Session_Min": "Session (min)",
        "Total_Events": "Total Events",
        "Questions": "Questions",
        "Hviske_Logs": "Hviske Logs",
        "Code_Runs": "Code Runs",
        "Working_Runs": "Working Runs",
        "Compile_Rate": "Compile Rate",
        "Verified_Events": "Verified Events",
        "Unique_Ex_Solved": "Unique Ex Solved",
        "Mean_Confidence_Pct": "Mean Conf (%)",
        "Mean_Weighted_Support": "Weighted Support",
    }

    # Row 3: Super-headers grouping columns by Condition Label
    ws_wide.merge_cells(start_row=3, start_column=1, end_row=3, end_column=len(overall_cols))
    ws_wide.cell(row=3, column=1, value="PARTICIPANT & OVERALL TOTALS")
    for c in range(1, len(overall_cols) + 1):
        cell = ws_wide.cell(row=3, column=c)
        cell.fill = NAVY_FILL
        cell.font = FONT_HDR
        cell.alignment = Alignment(horizontal="center", vertical="center")
        cell.border = BORDER_CELL

    curr_col = len(overall_cols) + 1
    num_metrics = len(metric_names)
    for idx, lbl in enumerate(labels):
        g_fill = GROUP_PALETTE[idx % len(GROUP_PALETTE)]
        end_col = curr_col + num_metrics - 1
        ws_wide.merge_cells(start_row=3, start_column=curr_col, end_row=3, end_column=end_col)
        ws_wide.cell(row=3, column=curr_col, value=f"CONDITION LABEL: {lbl}")
        for c in range(curr_col, end_col + 1):
            cell = ws_wide.cell(row=3, column=c)
            cell.fill = g_fill
            cell.font = FONT_HDR
            cell.alignment = Alignment(horizontal="center", vertical="center")
            cell.border = BORDER_CELL
        curr_col = end_col + 1
    ws_wide.row_dimensions[3].height = 24

    # Row 4: Metric Sub-headers
    sub_headers = [
        "Participant ID",
        "All Events",
        "All Questions",
        "All Runs",
        "All Working Runs",
        "All Unique Ex Solved",
    ]
    for lbl in labels:
        for m in metric_names:
            sub_headers.append(clean_metric_labels[m])

    for c_idx, h_text in enumerate(sub_headers, start=1):
        cell = ws_wide.cell(row=4, column=c_idx, value=h_text)
        if c_idx <= len(overall_cols):
            cell.fill = NAVY_FILL
        else:
            lbl_idx = (c_idx - len(overall_cols) - 1) // num_metrics
            cell.fill = GROUP_PALETTE[lbl_idx % len(GROUP_PALETTE)]
        cell.font = FONT_HDR
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = BORDER_CELL
    ws_wide.row_dimensions[4].height = 28

    start_data_row = 5
    for r_offset, row_vals in enumerate(wide_df.itertuples(index=False)):
        r_idx = start_data_row + r_offset
        fill = ZEBRA_FILL if r_idx % 2 == 0 else WHITE_FILL
        for c_idx, val in enumerate(row_vals, start=1):
            clean_val = None if pd.isna(val) else val
            cell = ws_wide.cell(row=r_idx, column=c_idx, value=clean_val)
            cell.font = FONT_BOLD if c_idx == 1 else FONT_REG
            cell.fill = fill
            cell.border = BORDER_CELL
            cell.alignment = Alignment(horizontal="center", vertical="center")

            hdr = sub_headers[c_idx - 1]
            if clean_val is not None:
                if hdr in ("Session (min)", "Mean Conf (%)"):
                    cell.number_format = "0.0"
                elif hdr == "Compile Rate":
                    cell.number_format = "0.0%"
                elif hdr == "Weighted Support":
                    cell.number_format = "0.000"
                elif c_idx > 1:
                    cell.number_format = "0"
        ws_wide.row_dimensions[r_idx].height = 21

    end_data_row = start_data_row + len(wide_df) - 1
    tot_row = end_data_row + 1

    ws_wide.cell(row=tot_row, column=1, value="Total / Mean")
    for c_idx in range(2, len(sub_headers) + 1):
        col_ltr = get_column_letter(c_idx)
        hdr = sub_headers[c_idx - 1]
        cell = ws_wide.cell(row=tot_row, column=c_idx)
        if hdr in ("Session (min)", "Compile Rate", "Mean Conf (%)", "Weighted Support"):
            cell.value = f'=IFERROR(AVERAGE({col_ltr}{start_data_row}:{col_ltr}{end_data_row}), "-")'
            if hdr == "Compile Rate":
                cell.number_format = "0.0%"
            elif hdr == "Weighted Support":
                cell.number_format = "0.000"
            else:
                cell.number_format = "0.0"
        else:
            cell.value = f"=SUM({col_ltr}{start_data_row}:{col_ltr}{end_data_row})"
            cell.number_format = "0"

    for c_idx in range(1, len(sub_headers) + 1):
        cell = ws_wide.cell(row=tot_row, column=c_idx)
        cell.font = FONT_BOLD
        cell.fill = TOTAL_FILL
        cell.border = BORDER_TOTAL
        cell.alignment = Alignment(horizontal="center", vertical="center")
    ws_wide.row_dimensions[tot_row].height = 24

    ws_wide.freeze_panes = "B5"
    for c_idx in range(1, len(sub_headers) + 1):
        ws_wide.column_dimensions[get_column_letter(c_idx)].width = 15 if c_idx > 1 else 16

    # =========================================================================
    # TAB 2: Condition_Overview (Dynamic Formula Summary + Chart)
    # =========================================================================
    ws_cond = wb.create_sheet(title="Condition_Overview")
    ws_cond["A1"] = "Condition-Level Overview (Auto-Calculated via Excel Formulas)"
    ws_cond["A1"].font = FONT_TITLE
    ws_cond.row_dimensions[1].height = 26

    cond_headers = [
        "Condition Label", "Active Participants", "Total Events", "Questions Submitted",
        "Hviske Analyses", "Total Code Runs", "Working Runs", "Compile Success Rate",
        "Verified Events", "Mean Run Confidence (%)", "Mean Weighted Support"
    ]
    for c_idx, h in enumerate(cond_headers, start=1):
        cell = ws_cond.cell(row=3, column=c_idx, value=h)
        cell.fill = NAVY_FILL
        cell.font = FONT_HDR
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = BORDER_CELL
    ws_cond.row_dimensions[3].height = 28

    last_m_row = len(master_df) + 1
    m_cols = {name: get_column_letter(i + 1) for i, name in enumerate(master_df.columns)}
    c_lbl_col = m_cols["condition_label"]
    c_typ_col = m_cols["event_type"]
    c_wrk_col = m_cols["code_works"]
    c_cnf_col = m_cols["confidence_pct"]
    c_ws_col = m_cols["weighted_support_score"]

    for idx, lbl in enumerate(labels, start=4):
        fill = ZEBRA_FILL if idx % 2 == 0 else WHITE_FILL
        lbl_idx_zero = idx - 4
        lbl_events_col = get_column_letter(len(overall_cols) + lbl_idx_zero * num_metrics + 2)

        formulas = [
            lbl,
            f"=COUNT(Participant_By_Label!${lbl_events_col}${start_data_row}:${lbl_events_col}${end_data_row})",
            f"=COUNTIF(All_Events_Master!${c_lbl_col}$2:${c_lbl_col}${last_m_row}, A{idx})",
            f'=COUNTIFS(All_Events_Master!${c_lbl_col}$2:${c_lbl_col}${last_m_row}, A{idx}, All_Events_Master!${c_typ_col}$2:${c_typ_col}${last_m_row}, "question_submitted")',
            f'=COUNTIFS(All_Events_Master!${c_lbl_col}$2:${c_lbl_col}${last_m_row}, A{idx}, All_Events_Master!${c_typ_col}$2:${c_typ_col}${last_m_row}, "hviske_analysis")',
            f'=COUNTIFS(All_Events_Master!${c_lbl_col}$2:${c_lbl_col}${last_m_row}, A{idx}, All_Events_Master!${c_typ_col}$2:${c_typ_col}${last_m_row}, "run_code")',
            f'=COUNTIFS(All_Events_Master!${c_lbl_col}$2:${c_lbl_col}${last_m_row}, A{idx}, All_Events_Master!${c_typ_col}$2:${c_typ_col}${last_m_row}, "run_code", All_Events_Master!${c_wrk_col}$2:${c_wrk_col}${last_m_row}, TRUE)',
            f"=IF(F{idx}>0, G{idx}/F{idx}, 0)",
            f'=COUNTIFS(All_Events_Master!${c_lbl_col}$2:${c_lbl_col}${last_m_row}, A{idx}, All_Events_Master!${c_typ_col}$2:${c_typ_col}${last_m_row}, "exercise_solution_verified")',
            f'=IFERROR(AVERAGEIFS(All_Events_Master!${c_cnf_col}$2:${c_cnf_col}${last_m_row}, All_Events_Master!${c_lbl_col}$2:${c_lbl_col}${last_m_row}, A{idx}, All_Events_Master!${c_typ_col}$2:${c_typ_col}${last_m_row}, "run_code"), "-")',
            f'=IFERROR(AVERAGEIFS(All_Events_Master!${c_ws_col}$2:${c_ws_col}${last_m_row}, All_Events_Master!${c_lbl_col}$2:${c_lbl_col}${last_m_row}, A{idx}, All_Events_Master!${c_typ_col}$2:${c_typ_col}${last_m_row}, "hviske_analysis"), "-")',
        ]
        for c_idx, val in enumerate(formulas, start=1):
            cell = ws_cond.cell(row=idx, column=c_idx, value=val)
            cell.font = FONT_BOLD if c_idx == 1 else FONT_REG
            cell.fill = fill
            cell.border = BORDER_CELL
            cell.alignment = Alignment(horizontal="center", vertical="center")
        ws_cond.cell(row=idx, column=8).number_format = "0.0%"
        ws_cond.cell(row=idx, column=10).number_format = "0.0"
        ws_cond.cell(row=idx, column=11).number_format = "0.000"
        ws_cond.row_dimensions[idx].height = 22

    c_tot_row = 4 + len(labels)
    end_c_row = c_tot_row - 1
    tot_f = [
        "Total / Overall",
        f"=COUNTA(Participant_By_Label!$A${start_data_row}:$A${end_data_row})",
        f"=SUM(C4:C{end_c_row})",
        f"=SUM(D4:D{end_c_row})",
        f"=SUM(E4:E{end_c_row})",
        f"=SUM(F4:F{end_c_row})",
        f"=SUM(G4:G{end_c_row})",
        f"=IF(F{c_tot_row}>0, G{c_tot_row}/F{c_tot_row}, 0)",
        f"=SUM(I4:I{end_c_row})",
        f'=IFERROR(AVERAGEIF(All_Events_Master!${c_typ_col}$2:${c_typ_col}${last_m_row}, "run_code", All_Events_Master!${c_cnf_col}$2:${c_cnf_col}${last_m_row}), "-")',
        f'=IFERROR(AVERAGEIF(All_Events_Master!${c_typ_col}$2:${c_typ_col}${last_m_row}, "hviske_analysis", All_Events_Master!${c_ws_col}$2:${c_ws_col}${last_m_row}), "-")',
    ]
    for c_idx, val in enumerate(tot_f, start=1):
        cell = ws_cond.cell(row=c_tot_row, column=c_idx, value=val)
        cell.font = FONT_BOLD
        cell.fill = TOTAL_FILL
        cell.border = BORDER_TOTAL
        cell.alignment = Alignment(horizontal="center", vertical="center")
    ws_cond.cell(row=c_tot_row, column=8).number_format = "0.0%"
    ws_cond.cell(row=c_tot_row, column=10).number_format = "0.0"
    ws_cond.cell(row=c_tot_row, column=11).number_format = "0.000"
    ws_cond.row_dimensions[c_tot_row].height = 24

    chart = BarChart()
    chart.type = "col"
    chart.grouping = "clustered"
    chart.title = "Events, Runs & Verified Solutions by Condition Label"
    chart.y_axis.title = "Count"
    chart.x_axis.title = "Condition Label"
    data_ref = Reference(ws_cond, min_col=3, min_row=3, max_col=9, max_row=end_c_row)
    cats_ref = Reference(ws_cond, min_col=1, min_row=4, max_row=end_c_row)
    chart.add_data(data_ref, titles_from_data=True)
    chart.set_categories(cats_ref)
    chart.width = 18
    chart.height = 10
    ws_cond.add_chart(chart, f"A{c_tot_row + 2}")

    for c_idx in range(1, len(cond_headers) + 1):
        ws_cond.column_dimensions[get_column_letter(c_idx)].width = 19

    # =========================================================================
    # TAB 3: All_Events_Master (Complete Flattened Event Log)
    # =========================================================================
    ws_master = wb.create_sheet(title="All_Events_Master")
    m_headers = list(master_df.columns)
    ws_master.append(m_headers)

    for c_idx in range(1, len(m_headers) + 1):
        cell = ws_master.cell(row=1, column=c_idx)
        cell.fill = NAVY_FILL
        cell.font = FONT_HDR
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = BORDER_CELL
    ws_master.row_dimensions[1].height = 26

    for r_idx, row_vals in enumerate(master_df.itertuples(index=False), start=2):
        fill = ZEBRA_FILL if r_idx % 2 == 0 else WHITE_FILL
        for c_idx, val in enumerate(row_vals, start=1):
            clean_val = None if pd.isna(val) else val
            cell = ws_master.cell(row=r_idx, column=c_idx, value=clean_val)
            cell.font = FONT_REG
            cell.fill = fill
            cell.border = BORDER_CELL
        ws_master.row_dimensions[r_idx].height = 20

    ws_master.freeze_panes = "F2"
    ws_master.auto_filter.ref = f"A1:{get_column_letter(len(m_headers))}{len(master_df) + 1}"

    ws_col_ltr = m_cols["weighted_support_score"]
    ws_master.conditional_formatting.add(
        f"{ws_col_ltr}2:{ws_col_ltr}{len(master_df) + 1}",
        ColorScaleRule(
            start_type="num", start_value=0, start_color="63BE7B",
            mid_type="num", mid_value=0.5, mid_color="FFEB84",
            end_type="num", end_value=1, end_color="F8696B",
        ),
    )

    for c_idx, col_name in enumerate(m_headers, start=1):
        ws_master.column_dimensions[get_column_letter(c_idx)].width = (
            24 if col_name in ("question", "transcription", "belief_text", "submitted_code", "compiled_code") else 16
        )

    wb.save(xlsx_path)
    print(f"Exported '{xlsx_path}' successfully ({len(wide_df)} participants across labels {labels}, {len(master_df)} total events).")


if __name__ == "__main__":
    input_csv = (
        sys.argv[1]
        if len(sys.argv) > 1
        else str(Path(__file__).resolve().parent.parent / "pear_exports" / "events.csv")
    )
    output_xlsx = (
        sys.argv[2]
        if len(sys.argv) > 2
        else str(Path(__file__).resolve().parent / "Participant_Label_Analysis.xlsx")
    )
    export_to_excel(input_csv, output_xlsx)