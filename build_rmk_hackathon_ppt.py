import os
from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN
from pptx.enum.shapes import MSO_SHAPE

def build_rmk_presentation():
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    blank_layout = prs.slide_layouts[6]

    # Dark slate / black color palette matching finalist standard
    C_BLACK = RGBColor(15, 23, 42)
    C_BLUE = RGBColor(37, 99, 235)
    C_RED = RGBColor(225, 29, 72)
    C_GREEN = RGBColor(16, 185, 129)
    C_GRAY = RGBColor(100, 116, 139)
    C_WHITE = RGBColor(255, 255, 255)
    C_BG_CARD = RGBColor(248, 250, 252)

    # ---------------------------------------------------------
    # SLIDE 1: TITLE & TEAM HEXAHACK (RMK Innovate Hackathon)
    # ---------------------------------------------------------
    s1 = prs.slides.add_slide(blank_layout)
    
    # Title Box
    t1 = s1.shapes.add_textbox(Inches(0.8), Inches(0.8), Inches(11.733), Inches(1.2))
    tf1 = t1.text_frame
    p1 = tf1.paragraphs[0]
    p1.text = "AI DISASTER COMMAND CENTER"
    p1.font.name = "Arial Black"
    p1.font.size = Pt(36)
    p1.font.bold = True
    p1.font.color.rgb = C_BLACK

    p1_sub = tf1.add_paragraph()
    p1_sub.text = "Agentic AI-Powered Intelligent Disaster Response & Coordination Platform"
    p1_sub.font.size = Pt(16)
    p1_sub.font.bold = True
    p1_sub.font.color.rgb = C_BLUE

    # Event Badge
    badge1 = s1.shapes.add_textbox(Inches(9.5), Inches(0.6), Inches(3.0), Inches(0.8))
    tf_b1 = badge1.text_frame
    p_b1 = tf_b1.paragraphs[0]
    p_b1.text = "RMK INNOVATE HACKATHON"
    p_b1.alignment = PP_ALIGN.RIGHT
    p_b1.font.bold = True
    p_b1.font.size = Pt(12)
    p_b1.font.color.rgb = C_RED

    # Team Card Box
    t_box = s1.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(0.8), Inches(2.2), Inches(11.733), Inches(4.5))
    t_box.fill.solid()
    t_box.fill.fore_color.rgb = C_BG_CARD
    t_box.line.color.rgb = C_BLUE
    t_box.line.width = Pt(1.5)

    tf_tbox = t_box.text_frame
    p_t_head = tf_tbox.paragraphs[0]
    p_t_head.text = "👥 TEAM HEXAHACK"
    p_t_head.font.name = "Arial Black"
    p_t_head.font.size = Pt(22)
    p_t_head.font.color.rgb = C_BLACK

    p_t_comp = tf_tbox.add_paragraph()
    p_t_comp.text = "TEAM COMPOSITION: 6 Members • 1 IV Year • 3 III Year • 2 II Year • Department of AI & Data Science (ADS)"
    p_t_comp.font.size = Pt(13)
    p_t_comp.font.bold = True
    p_t_comp.font.color.rgb = C_BLUE

    # Team Members Grid (2 Columns)
    members = [
        ("Kamaly B.", "IV Year", "ADS"),
        ("Agilesh R", "III Year", "ADS"),
        ("Gowtham Balaji P", "III Year", "ADS"),
        ("Donthamsetty Sai Satwika", "III Year", "ADS"),
        ("N. Navaneeth Chowdary", "II Year", "ADS"),
        ("T S NagaThilak", "II Year", "ADS")
    ]

    for idx, (name, year, dept) in enumerate(members):
        col = idx % 2
        row = idx // 2
        m_box = s1.shapes.add_textbox(Inches(1.2 + col * 5.8), Inches(3.4 + row * 1.0), Inches(5.2), Inches(0.8))
        m_tf = m_box.text_frame
        pm1 = m_tf.paragraphs[0]
        pm1.text = f"• {name}"
        pm1.font.bold = True
        pm1.font.size = Pt(14)
        pm1.font.color.rgb = C_BLACK

        pm2 = m_tf.add_paragraph()
        pm2.text = f"   {year} | Department of {dept}"
        pm2.font.size = Pt(11)
        pm2.font.color.rgb = C_GRAY

    # Footer line
    ft1 = s1.shapes.add_textbox(Inches(0.8), Inches(6.9), Inches(11.733), Inches(0.4))
    ft1.text_frame.text = "RMK Innovate Hackathon Submission • Team Hexahack • Slide 1"
    ft1.text_frame.paragraphs[0].font.size = Pt(9)
    ft1.text_frame.paragraphs[0].font.color.rgb = C_GRAY

    # ---------------------------------------------------------
    # SLIDE 2: SOLUTION + PROTOTYPE (Exact Reference Layout)
    # ---------------------------------------------------------
    s2 = prs.slides.add_slide(blank_layout)

    img_slide2 = r"C:\Users\hp\.gemini\antigravity-ide\brain\c8a29d54-247d-4ba7-a392-d2cc74303edc\sih_presentation_slide_2_1789451011408.jpg"
    if os.path.exists(img_slide2):
        s2.shapes.add_picture(img_slide2, Inches(0), Inches(0), Inches(13.333), Inches(7.5))
    else:
        s2.shapes.add_textbox(Inches(3.2), Inches(0.2), Inches(6.8), Inches(0.6)).text_frame.text = "SOLUTION + PROTOTYPE"

    # ---------------------------------------------------------
    # SLIDE 3: TECHNICAL APPROACH (Exact Reference Layout)
    # ---------------------------------------------------------
    s3 = prs.slides.add_slide(blank_layout)

    img_slide3 = r"C:\Users\hp\.gemini\antigravity-ide\brain\c8a29d54-247d-4ba7-a392-d2cc74303edc\rmk_slide_3_technical_approach_perfect_1789456799846.jpg"
    if os.path.exists(img_slide3):
        s3.shapes.add_picture(img_slide3, Inches(0), Inches(0), Inches(13.333), Inches(7.5))
    else:
        s3.shapes.add_textbox(Inches(3.2), Inches(0.2), Inches(6.8), Inches(0.6)).text_frame.text = "TECHNICAL APPROACH"

    # ---------------------------------------------------------
    # SLIDE 4: FEASIBILITY AND VIABILITY (Exact Reference Layout)
    # ---------------------------------------------------------
    s4 = prs.slides.add_slide(blank_layout)

    img_slide4 = r"C:\Users\hp\.gemini\antigravity-ide\brain\c8a29d54-247d-4ba7-a392-d2cc74303edc\rmk_slide_4_feasibility_viability_perfect_1789456582320.jpg"
    if os.path.exists(img_slide4):
        s4.shapes.add_picture(img_slide4, Inches(0), Inches(0), Inches(13.333), Inches(7.5))
    else:
        s4.shapes.add_textbox(Inches(3.2), Inches(0.2), Inches(6.8), Inches(0.6)).text_frame.text = "FEASIBILITY AND VIABILITY"

    # ---------------------------------------------------------
    # SLIDE 5: IMPACTS AND BENEFITS (Exact Reference Layout)
    # ---------------------------------------------------------
    s5 = prs.slides.add_slide(blank_layout)

    img_slide5 = r"C:\Users\hp\.gemini\antigravity-ide\brain\c8a29d54-247d-4ba7-a392-d2cc74303edc\rmk_slide_5_impacts_benefits_perfect_1789453611233.jpg"
    if os.path.exists(img_slide5):
        s5.shapes.add_picture(img_slide5, Inches(0), Inches(0), Inches(13.333), Inches(7.5))
    else:
        s5.shapes.add_textbox(Inches(3.2), Inches(0.2), Inches(6.8), Inches(0.6)).text_frame.text = "IMPACTS AND BENEFITS"

    # ---------------------------------------------------------
    # SLIDE 6: RESEARCH AND REFERENCES (No GitHub/Proof Links)
    # ---------------------------------------------------------
    s6 = prs.slides.add_slide(blank_layout)

    img_slide6 = r"C:\Users\hp\.gemini\antigravity-ide\brain\c8a29d54-247d-4ba7-a392-d2cc74303edc\rmk_slide_6_no_github_1789453419980.jpg"
    if os.path.exists(img_slide6):
        s6.shapes.add_picture(img_slide6, Inches(0), Inches(0), Inches(13.333), Inches(7.5))
    else:
        s6.shapes.add_textbox(Inches(3.2), Inches(0.2), Inches(6.8), Inches(0.6)).text_frame.text = "RESEARCH AND REFERENCES"

    # Save presentation
    output_path = r"C:\Users\hp\.gemini\antigravity-ide\scratch\RMK_Innovate_Hackathon_AI_Disaster_Command_Center.pptx"
    prs.save(output_path)
    print(f"Presentation saved successfully at {output_path}")

if __name__ == "__main__":
    build_rmk_presentation()
