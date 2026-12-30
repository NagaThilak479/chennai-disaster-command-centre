import os
from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor
# pyrefly: ignore[missing-import]
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
# pyrefly: ignore[missing-import]
from pptx.enum.shapes import MSO_SHAPE

def create_sih_pptx():
    prs = Presentation()
    # 16:9 Widescreen dimensions
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    blank_layout = prs.slide_layouts[6] # blank slide layout

    # ==========================================
    # SLIDE 2: SOLUTION + PROTOTYPE
    # ==========================================
    slide = prs.slides.add_slide(blank_layout)

    # 1. Header Line Text: TEAM HEXAHACK (Top-Left)
    tx_team = slide.shapes.add_textbox(Inches(0.6), Inches(0.4), Inches(3.0), Inches(0.4))
    tf_team = tx_team.text_frame
    tf_team.text = "TEAM HEXAHACK"
    tf_team.paragraphs[0].font.bold = True
    tf_team.paragraphs[0].font.size = Pt(13)
    tf_team.paragraphs[0].font.color.rgb = RGBColor(15, 23, 42)

    # 2. Main Title: AI DISASTER COMMAND CENTER (Top-Center)
    tx_title = slide.shapes.add_textbox(Inches(3.2), Inches(0.25), Inches(6.8), Inches(0.7))
    tf_title = tx_title.text_frame
    p_title = tf_title.paragraphs[0]
    p_title.text = "AI DISASTER COMMAND CENTER"
    p_title.alignment = PP_ALIGN.CENTER
    p_title.font.bold = True
    p_title.font.name = "Arial Black"
    p_title.font.size = Pt(28)
    p_title.font.color.rgb = RGBColor(0, 0, 0)

    # 3. Top-Right Badge: SMART INDIA HACKATHON 2026
    tx_badge = slide.shapes.add_textbox(Inches(9.8), Inches(0.3), Inches(3.0), Inches(0.6))
    tf_badge = tx_badge.text_frame
    p_badge1 = tf_badge.paragraphs[0]
    p_badge1.text = "SMART INDIA HACKATHON"
    p_badge1.alignment = PP_ALIGN.RIGHT
    p_badge1.font.bold = True
    p_badge1.font.size = Pt(11)
    p_badge1.font.color.rgb = RGBColor(15, 23, 42)
    p_badge2 = tf_badge.add_paragraph()
    p_badge2.text = "2026"
    p_badge2.alignment = PP_ALIGN.RIGHT
    p_badge2.font.bold = True
    p_badge2.font.size = Pt(13)
    p_badge2.font.color.rgb = RGBColor(37, 99, 235)

    # 4. Black Pill Labels: [SOLUTION] and [PROTOTYPE]
    # Solution Pill
    pill1 = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(1.8), Inches(1.05), Inches(1.8), Inches(0.38))
    pill1.fill.solid()
    pill1.fill.fore_color.rgb = RGBColor(0, 0, 0)
    pill1.line.fill.background()
    p1_tf = pill1.text_frame
    p1_tf.text = "[SOLUTION]"
    p1_tf.paragraphs[0].alignment = PP_ALIGN.CENTER
    p1_tf.paragraphs[0].font.bold = True
    p1_tf.paragraphs[0].font.size = Pt(11)
    p1_tf.paragraphs[0].font.color.rgb = RGBColor(255, 255, 255)

    # Prototype Pill
    pill2 = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(8.4), Inches(1.05), Inches(1.8), Inches(0.38))
    pill2.fill.solid()
    pill2.fill.fore_color.rgb = RGBColor(0, 0, 0)
    pill2.line.fill.background()
    p2_tf = pill2.text_frame
    p2_tf.text = "[PROTOTYPE]"
    p2_tf.paragraphs[0].alignment = PP_ALIGN.CENTER
    p2_tf.paragraphs[0].font.bold = True
    p2_tf.paragraphs[0].font.size = Pt(11)
    p2_tf.paragraphs[0].font.color.rgb = RGBColor(255, 255, 255)

    # 5. LEFT SECTION: OUR SOLUTION
    tx_sol_hdr = slide.shapes.add_textbox(Inches(0.6), Inches(1.5), Inches(5.6), Inches(0.4))
    tf_sol_hdr = tx_sol_hdr.text_frame
    p_sol = tf_sol_hdr.paragraphs[0]
    p_sol.text = "OUR SOLUTION"
    p_sol.font.bold = True
    p_sol.font.size = Pt(20)
    p_sol.font.color.rgb = RGBColor(15, 23, 42)

    # Solution Main Statement
    tx_sol_desc = slide.shapes.add_textbox(Inches(0.6), Inches(1.9), Inches(5.6), Inches(0.8))
    tf_sol_desc = tx_sol_desc.text_frame
    tf_sol_desc.word_wrap = True
    p_sd = tf_sol_desc.paragraphs[0]
    p_sd.text = "AI Disaster Command Center is an Agentic AI platform that combines citizen reports, sensors, maps and emergency resources for faster, safer and more coordinated disaster response."
    p_sd.font.size = Pt(11)
    p_sd.font.bold = True
    p_sd.font.color.rgb = RGBColor(30, 41, 59)

    # Bullet Points Column 1 & Column 2
    # Col 1 (Left)
    tx_col1 = slide.shapes.add_textbox(Inches(0.6), Inches(2.7), Inches(2.7), Inches(2.6))
    tf_col1 = tx_col1.text_frame
    tf_col1.word_wrap = True

    pts1 = [
        ("Multi-Agent Disaster Intelligence", "Understands reports & extracts incident type, location, severity & people affected; assesses risk and prioritizes."),
        ("Intelligent Resource Coordination", "Finds available rescue teams & medical support using Priority + Capability + Availability + Proximity."),
        ("Dynamic Route Optimization", "Leaflet + OpenStreetMap + OSRM display incidents, identify blocked roads & recalculate routes.")
    ]

    for title, desc in pts1:
        p_t = tf_col1.add_paragraph() if tf_col1.paragraphs[0].text else tf_col1.paragraphs[0]
        p_t.text = f"• {title}"
        p_t.font.bold = True
        p_t.font.size = Pt(10)
        p_t.font.color.rgb = RGBColor(15, 23, 42)
        
        p_d = tf_col1.add_paragraph()
        p_d.text = f"  {desc}"
        p_d.font.size = Pt(8.5)
        p_d.font.color.rgb = RGBColor(71, 85, 105)

    # Col 2 (Right of Left Section)
    tx_col2 = slide.shapes.add_textbox(Inches(3.4), Inches(2.7), Inches(2.8), Inches(2.6))
    tf_col2 = tx_col2.text_frame
    tf_col2.word_wrap = True

    pts2 = [
        ("Continuous Response Monitoring", "REPORTED -> ANALYZING -> PRIORITIZED -> ASSIGNED -> EN ROUTE -> RESOLVED pipeline."),
        ("What-If Disaster Simulation", "Simulate changing conditions and update Risk -> Resources -> Routes -> Actions."),
        ("Human-in-the-Loop Safety", "AI assists commanders while final emergency decisions remain under human approval.")
    ]

    for title, desc in pts2:
        p_t = tf_col2.add_paragraph() if tf_col2.paragraphs[0].text else tf_col2.paragraphs[0]
        p_t.text = f"• {title}"
        p_t.font.bold = True
        p_t.font.size = Pt(10)
        p_t.font.color.rgb = RGBColor(15, 23, 42)
        
        p_d = tf_col2.add_paragraph()
        p_d.text = f"  {desc}"
        p_d.font.size = Pt(8.5)
        p_d.font.color.rgb = RGBColor(71, 85, 105)

    # Left Emphasis Callout
    tx_emp = slide.shapes.add_textbox(Inches(0.6), Inches(5.4), Inches(5.6), Inches(0.4))
    tf_emp = tx_emp.text_frame
    p_emp = tf_emp.paragraphs[0]
    p_emp.text = "We transform scattered emergency information into coordinated action."
    p_emp.font.bold = True
    p_emp.font.size = Pt(11)
    p_emp.font.color.rgb = RGBColor(15, 23, 42)

    # Blue Pipeline Buttons (REPORT -> UNDERSTAND -> PRIORITIZE -> COORDINATE -> ADAPT)
    steps = ["REPORT", "UNDERSTAND", "PRIORITIZE", "COORDINATE", "ADAPT"]
    btn_w = Inches(1.08)
    for i, step in enumerate(steps):
        btn = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(0.6 + i * 1.12), Inches(5.85), btn_w, Inches(0.32))
        btn.fill.solid()
        btn.fill.fore_color.rgb = RGBColor(37, 99, 235)
        btn.line.fill.background()
        btf = btn.text_frame
        btf.text = step
        btf.paragraphs[0].alignment = PP_ALIGN.CENTER
        btf.paragraphs[0].font.bold = True
        btf.paragraphs[0].font.size = Pt(8.5)
        btf.paragraphs[0].font.color.rgb = RGBColor(255, 255, 255)

    # 6. RIGHT SECTION: PROTOTYPE VISUAL GRAPHIC
    img_path = r"C:\Users\hp\.gemini\antigravity-ide\brain\c8a29d54-247d-4ba7-a392-d2cc74303edc\sih_presentation_slide_2_1789451011408.jpg"
    if os.path.exists(img_path):
        # Insert high resolution graphic preview on right side
        slide.shapes.add_picture(img_path, Inches(6.5), Inches(1.5), Inches(6.3), Inches(4.5))

    # 7. BOTTOM SECTION: WHY WE STAND OUT?
    tx_stand = slide.shapes.add_textbox(Inches(0.6), Inches(6.25), Inches(12.0), Inches(0.35))
    tf_stand = tx_stand.text_frame
    p_st = tf_stand.paragraphs[0]
    p_st.text = "WHY WE STAND OUT ?"
    p_st.font.bold = True
    p_st.font.size = Pt(13)
    p_st.font.color.rgb = RGBColor(15, 23, 42)

    # 4 Feature Columns
    feats = [
        ("Agentic Decision Engine", "Understands incidents, assesses risk and recommends next response action."),
        ("Adaptive Response", "Continuously re-plans routes, resources and priorities as disaster conditions change."),
        ("Dynamic Routing", "Combines incident data with maps to recommend efficient response routes."),
        ("Human-in-the-Loop", "AI assists commanders while final emergency decisions remain under human approval.")
    ]

    col_w = Inches(2.9)
    for i, (f_title, f_desc) in enumerate(feats):
        f_box = slide.shapes.add_textbox(Inches(0.6 + i * 3.0), Inches(6.6), col_w, Inches(0.6))
        f_tf = f_box.text_frame
        f_tf.word_wrap = True
        
        pf_t = f_tf.paragraphs[0]
        pf_t.text = f_title
        pf_t.font.bold = True
        pf_t.font.size = Pt(9.5)
        pf_t.font.color.rgb = RGBColor(15, 23, 42)

        pf_d = f_tf.add_paragraph()
        pf_d.text = f_desc
        pf_d.font.size = Pt(8.0)
        pf_d.font.color.rgb = RGBColor(100, 116, 139)

    # 8. Footnote Tech Stack Line (Bottom Edge)
    tx_ft = slide.shapes.add_textbox(Inches(0.6), Inches(7.2), Inches(12.0), Inches(0.25))
    tf_ft = tx_ft.text_frame
    p_ft = tf_ft.paragraphs[0]
    p_ft.text = "React.js • FastAPI • PostgreSQL • LangChain • Gemini/Llama 3 • Leaflet • OpenStreetMap • OSRM • Docker"
    p_ft.font.size = Pt(8)
    p_ft.font.color.rgb = RGBColor(148, 163, 184)

    # Save presentation
    output_pptx = r"C:\Users\hp\.gemini\antigravity-ide\scratch\SIH_2026_AI_Disaster_Command_Center_Slide2.pptx"
    prs.save(output_pptx)
    print(f"Presentation generated successfully at {output_pptx}!")

if __name__ == "__main__":
    create_sih_pptx()
