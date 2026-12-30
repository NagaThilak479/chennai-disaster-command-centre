import os
from PIL import Image, ImageDraw, ImageFont

def generate_slide_2_bold():
    # 16:9 Widescreen ultra high-resolution canvas
    W, H = 2400, 1350
    img = Image.new('RGB', (W, H), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)

    # Fonts - ALL BOLD heavy fonts for crystal clear readability!
    font_dir = "C:/Windows/Fonts/"
    f_title = ImageFont.truetype(font_dir + "arialbd.ttf", 52)
    f_header = ImageFont.truetype(font_dir + "arialbd.ttf", 26)
    f_sub_header = ImageFont.truetype(font_dir + "arialbd.ttf", 22)
    f_bold_lg = ImageFont.truetype(font_dir + "arialbd.ttf", 18)
    f_bold_md = ImageFont.truetype(font_dir + "arialbd.ttf", 16)
    f_bold_sm = ImageFont.truetype(font_dir + "arialbd.ttf", 14)

    # Colors
    C_BLACK = (15, 23, 42)
    C_BLUE_DARK = (30, 58, 138)
    C_BLUE = (37, 99, 235)
    C_BLUE_LIGHT = (239, 246, 255)
    C_GREEN_DARK = (6, 95, 70)
    C_GREEN = (16, 185, 129)
    C_RED_DARK = (159, 18, 57)
    C_RED = (225, 29, 72)
    C_RED_LIGHT = (254, 242, 242)
    C_GRAY_DARK = (51, 65, 85)
    C_GRAY_LIGHT = (248, 250, 252)
    C_BORDER_DARK = (51, 65, 85)
    C_PILL = (15, 23, 42)
    C_ORANGE_DARK = (180, 83, 9)

    # Helper function for rounded cards
    def draw_card(rect, bg=C_GRAY_LIGHT, border=C_BORDER_DARK, radius=10, width=2):
        x1, y1, x2, y2 = rect
        draw.rounded_rectangle([x1, y1, x2, y2], radius=radius, fill=bg, outline=border, width=width)

    # Helper function for header pill
    def draw_pill(x, y, text, bg=C_PILL, text_color=(255, 255, 255)):
        bbox = f_bold_md.getbbox(text)
        w = bbox[2] - bbox[0] + 36
        h = 38
        draw.rounded_rectangle([x, y, x + w, y + h], radius=19, fill=bg)
        draw.text((x + 18, y + 8), text, font=f_bold_md, fill=text_color)

    # -------------------------------------------------------------------------
    # 1. TOP HEADER ROW
    # -------------------------------------------------------------------------
    # Top Left Brand Badge
    draw.ellipse([40, 20, 160, 68], fill=(239, 246, 255), outline=C_BLUE_DARK, width=3)
    draw.text((58, 32), "HexaHack", font=f_bold_md, fill=C_BLUE_DARK)

    # Top Center Title
    draw.text((820, 15), "AI DISASTER COMMAND CENTER", font=f_title, fill=C_BLACK)

    # Top Right Event Badge
    draw.ellipse([2120, 12, 2360, 75], fill=(236, 253, 245), outline=C_GREEN_DARK, width=3)
    draw.text((2138, 24), "RMK INNOVATE", font=f_bold_md, fill=C_GREEN_DARK)
    draw.text((2175, 46), "2026", font=f_bold_md, fill=C_GREEN_DARK)

    # -------------------------------------------------------------------------
    # 2. LEFT HALF: SOLUTION SECTION (x=40 to 1170)
    # -------------------------------------------------------------------------
    # Solution Pill
    draw_pill(500, 85, "SOLUTION", bg=C_BLACK)

    # Solution Main Statement Paragraph
    draw.text((50, 135), "AI Disaster Command Center is an emergency response platform that combines App, Web,", font=f_sub_header, fill=C_BLACK)
    draw.text((50, 168), "and IoT for a faster, safer, and more efficient disaster management process.", font=f_sub_header, fill=C_BLACK)

    # 2 Columns of Bullets
    # Column 1 (Left: x=50 to 560)
    b1_items = [
        ("• Web dashboard for supervisors", "to monitor activities, plan routes, track tasks,", "and handover dispatches"),
        ("• AI-powered assistant suggests", "disaster routing and assigns the right personnel", "to handle dispatches"),
        ("• OCR is used to scan and convert", "paper logbooks into easy template-based", "digital forms")
    ]
    for i, (head, sub1, sub2) in enumerate(b1_items):
        y_pos = 215 + i * 115
        draw.text((50, y_pos), head, font=f_bold_lg, fill=C_BLACK)
        draw.text((50, y_pos + 24), sub1, font=f_bold_md, fill=C_GRAY_DARK)
        draw.text((50, y_pos + 46), sub2, font=f_bold_md, fill=C_GRAY_DARK)

    # Column 2 (Right of left side: x=610 to 1170)
    b2_items = [
        ("• Mobile app for field responders", "to view shift details and log events like hazards,", "alerts, victims, injuries, etc."),
        ("• Admin Dashboard for easy", "integration with existing NDMA/SDMA-compliant", "emergency operation plans"),
        ("• Easy data migration from", "existing municipal systems using data mapping", "and APIs")
    ]
    for i, (head, sub1, sub2) in enumerate(b2_items):
        y_pos = 215 + i * 115
        draw.text((610, y_pos), head, font=f_bold_lg, fill=C_BLACK)
        draw.text((610, y_pos + 24), sub1, font=f_bold_md, fill=C_GRAY_DARK)
        draw.text((610, y_pos + 46), sub2, font=f_bold_md, fill=C_GRAY_DARK)

    # Impact Callout Paragraph
    draw.text((50, 565), "We solve the problem with complete disaster emergency software tailored for India,", font=f_bold_lg, fill=C_BLACK)
    draw.text((50, 595), "offering digital dispatches, safety management, and AI/IoT for emergency efficiency.", font=f_bold_lg, fill=C_BLACK)

    draw.text((50, 635), "AI Disaster Command Center is ", font=f_bold_lg, fill=C_BLACK)
    draw.text((350, 635), "50% completed", font=f_bold_lg, fill=C_BLUE_DARK)
    draw.text((515, 635), "; testing and validation are ongoing.", font=f_bold_lg, fill=C_BLACK)

    # WHY WE STAND OUT Header & Blue Pill
    draw_pill(50, 685, "WHY WE STAND OUT ?", bg=C_BLACK)

    # Light Blue Banner Box
    draw_card([340, 685, 1170, 725], bg=C_BLUE_LIGHT, border=C_BLUE_DARK, width=2)
    draw.text((355, 695), "Our AI/IoT solution digitalizes emergency operation plans, making it dynamic for tracking & updates.", font=f_bold_sm, fill=C_BLUE_DARK)

    # 4 Bottom Feature Columns (y=745 to 1280)
    feats_standout = [
        ("Predictive Simulation & Analysis AI Engine", "Supervisors can simulate disaster dispatches, estimate resource needs for better decisions.", C_BLUE_DARK),
        ("Optimizing Workflows & Emergency Resources", "Our AI predicts hazards, plans dispatches, assigns tasks, optimizes emergency resources.", C_ORANGE_DARK),
        ("Cross-Platform Solution with Docker Integration", "Our Product ensures consistent performance and accessibility across different environments.", C_BLUE_DARK),
        ("Scalable IoT Deployment for Cross Validation", "Our IoT devices ensure safety and response efficiency, even if no internet connection.", C_GREEN_DARK)
    ]
    for i, (title, desc, accent) in enumerate(feats_standout):
        x_left = 50 + i * 282
        draw_card([x_left, 745, x_left + 268, 1280], bg=C_GRAY_LIGHT, border=C_BORDER_DARK, width=2)
        
        # Accent Top Bar
        draw.rounded_rectangle([x_left, 745, x_left + 268, 780], radius=6, fill=accent)
        draw.text((x_left + 15, 754), f"0{i+1}. FEATURE", font=f_bold_sm, fill=(255, 255, 255))

        # Title formatting inside card
        words = title.split()
        t_lines = []
        cur_l = ""
        for w in words:
            if len(cur_l + " " + w) < 20:
                cur_l += (" " if cur_l else "") + w
            else:
                t_lines.append(cur_l)
                cur_l = w
        if cur_l:
            t_lines.append(cur_l)

        for idx_l, tl in enumerate(t_lines[:3]):
            draw.text((x_left + 10, 795 + idx_l * 24), tl, font=f_bold_md, fill=C_BLACK)

        # Description formatting inside card
        d_words = desc.split()
        d_lines = []
        cur_d = ""
        for w in d_words:
            if len(cur_d + " " + w) < 22:
                cur_d += (" " if cur_d else "") + w
            else:
                d_lines.append(cur_d)
                cur_d = w
        if cur_d:
            d_lines.append(cur_d)

        for idx_d, dl in enumerate(d_lines[:6]):
            draw.text((x_left + 10, 890 + idx_d * 22), dl, font=f_bold_sm, fill=C_GRAY_DARK)

    # -------------------------------------------------------------------------
    # 3. RIGHT HALF: PROTOTYPE SECTION (x=1200 to 2360)
    # -------------------------------------------------------------------------
    # Prototype Pill
    draw_pill(1200, 85, "PROTOTYPE", bg=C_BLACK)

    # Top Subtext Banner
    draw_card([1410, 85, 2360, 125], bg=C_BLUE_LIGHT, border=C_BLUE_DARK, width=2)
    draw.text((1425, 95), "We support 10+ languages with an easy UI/UX, hassle-free logging of dispatches using smart voice controls", font=f_bold_sm, fill=C_BLUE_DARK)

    # 4 Prototype Cards (2x2 Grid)
    # Card 1: Operator App / Field Responder App (Top Left)
    draw_card([1200, 140, 1760, 690], bg=(255, 255, 255), border=C_BLACK, width=2)
    draw.text((1330, 150), "Operator / Responder App", font=f_header, fill=C_BLACK)
    
    # Phone Frame inside Card 1
    draw_card([1220, 190, 1470, 670], bg=(15, 23, 42), border=C_BLUE_DARK, width=2)
    draw.rectangle([1230, 210, 1460, 660], fill=C_GRAY_LIGHT)
    draw.rectangle([1230, 210, 1460, 250], fill=C_BLUE_DARK)
    draw.text((1240, 222), "Field Responder", font=f_bold_md, fill=(255, 255, 255))
    
    draw_card([1240, 265, 1450, 340], bg=(255, 255, 255), border=C_BORDER_DARK, width=1)
    draw.text((1248, 275), "Assigned Shift Work", font=f_bold_sm, fill=C_BLACK)
    draw.text((1248, 300), "Chemical Spill Unit 4", font=f_bold_sm, fill=C_RED_DARK)

    draw_card([1240, 355, 1450, 430], bg=(255, 255, 255), border=C_BORDER_DARK, width=1)
    draw.text((1248, 365), "Submit Shift Log", font=f_bold_sm, fill=C_BLACK)
    draw.text((1248, 390), "Digital Form Ready", font=f_bold_sm, fill=C_GREEN_DARK)

    # Feature List inside Card 1 (Right side of phone)
    feats_op = [
        ("Track/View assigned", "Shift work dispatches"),
        ("Submit daily shift", "log digitally via app"),
        ("Track Health metrics", "of active responders"),
        ("View safety alerts", "in real-time on map")
    ]
    for i, (t1, t2) in enumerate(feats_op):
        draw_card([1490, 200 + i * 115, 1740, 290 + i * 115], bg=C_BLUE_LIGHT, border=C_BLUE_DARK, width=2)
        draw.text((1500, 212 + i * 115), t1, font=f_bold_sm, fill=C_BLACK)
        draw.text((1500, 238 + i * 115), t2, font=f_bold_sm, fill=C_BLUE_DARK)

    # Card 2: Safety Nodes / Hardware Node (Top Right)
    draw_card([1790, 140, 2360, 690], bg=(255, 255, 255), border=C_BLACK, width=2)
    draw.text((1970, 150), "Safety Nodes", font=f_header, fill=C_BLACK)

    # Mock Microcontroller Circuit Board Visual
    draw_card([1815, 195, 2335, 560], bg=(30, 41, 59), border=C_GREEN_DARK, width=3)
    draw.rectangle([1845, 230, 2010, 520], fill=(15, 23, 42), outline=C_GREEN, width=2) # ESP32 MCU
    draw.text((1860, 250), "ESP32 MCU", font=f_bold_lg, fill=C_GREEN)
    draw.text((1860, 290), "Wi-Fi Mesh", font=f_bold_md, fill=(255, 255, 255))
    draw.text((1860, 320), "LoRaWAN", font=f_bold_md, fill=(255, 255, 255))

    # Sensors on board
    draw.ellipse([2045, 240, 2135, 320], fill=C_RED, outline=(255, 255, 255), width=2) # Gas sensor
    draw.text((2058, 270), "GAS", font=f_bold_md, fill=(255, 255, 255))

    draw.ellipse([2170, 240, 2260, 320], fill=C_ORANGE_DARK, outline=(255, 255, 255), width=2) # Temp sensor
    draw.text((2182, 270), "TEMP", font=f_bold_md, fill=(255, 255, 255))

    draw.rectangle([2045, 360, 2260, 500], fill=(51, 65, 85), outline=C_BLUE, width=2)
    draw.text((2060, 380), "MOTION / GYRO", font=f_bold_md, fill=(255, 255, 255))
    draw.text((2060, 410), "Fall Detection", font=f_bold_sm, fill=C_GREEN)

    # Subtext inside Card 2
    draw.text((1815, 575), "Spread across hazard & disaster zones", font=f_bold_lg, fill=C_BLACK)
    draw.text((1815, 610), "Health monitoring of responders • Instant location of gas leak & hazards", font=f_bold_sm, fill=C_GRAY_DARK)

    # Card 3: Safety Vest (Bottom Left of prototype section)
    draw_card([1200, 710, 1760, 1280], bg=(255, 255, 255), border=C_BLACK, width=2)
    draw.text((1340, 720), "Safety Vest Hardware", font=f_header, fill=C_BLACK)

    # Vest visual mockup
    draw_card([1220, 765, 1740, 1200], bg=C_GRAY_LIGHT, border=C_BORDER_DARK, width=2)
    
    # Vest outline
    draw.polygon([(1340, 780), (1440, 780), (1470, 840), (1470, 1150), (1310, 1150), (1310, 840)], fill=(245, 158, 11), outline=C_BLACK, width=3)
    draw.text((1345, 860), "SMART VEST", font=f_bold_lg, fill=C_BLACK)
    draw.text((1335, 900), "ESP32 Embedded", font=f_bold_md, fill=C_BLACK)

    # Sensors on vest badges
    draw_card([1495, 800, 1720, 870], bg=C_RED_LIGHT, border=C_RED_DARK, width=2)
    draw.text((1505, 815), "SpO2 & Pulse Sensor", font=f_bold_md, fill=C_RED_DARK)

    draw_card([1495, 890, 1720, 960], bg=(254, 243, 199), border=C_ORANGE_DARK, width=2)
    draw.text((1505, 905), "Fall Detection Gyro", font=f_bold_md, fill=C_ORANGE_DARK)

    draw_card([1495, 980, 1720, 1050], bg=C_BLUE_LIGHT, border=C_BLUE_DARK, width=2)
    draw.text((1505, 995), "Toxic Gas Detector", font=f_bold_md, fill=C_BLUE_DARK)

    draw.text((1230, 1215), "IoT device for field responders included in the vest", font=f_bold_md, fill=C_BLACK)
    draw.text((1230, 1245), "Parameters: SpO2, Pulse, Fall detection, Gas monitoring", font=f_bold_sm, fill=C_GRAY_DARK)

    # Card 4: Command Center / Supervisor App (Bottom Right)
    draw_card([1790, 710, 2360, 1280], bg=(255, 255, 255), border=C_BLACK, width=2)
    draw.text((1940, 720), "Supervisor App (Desktop)", font=f_header, fill=C_BLACK)

    # Desktop Window Mockup
    draw_card([1810, 765, 2340, 1170], bg=(15, 23, 42), border=C_BLUE_DARK, width=3)
    draw.rectangle([1810, 765, 2340, 800], fill=(30, 41, 59))
    draw.ellipse([1825, 775, 1837, 787], fill=C_RED)
    draw.ellipse([1845, 775, 1857, 787], fill=C_ORANGE_DARK)
    draw.ellipse([1865, 775, 1877, 787], fill=C_GREEN)
    draw.text((1910, 772), "AI Disaster Command Monitor", font=f_bold_md, fill=(255, 255, 255))

    # Inner Dashboard Elements
    draw.rectangle([1825, 810, 2060, 1010], fill=(30, 41, 59))
    draw.text((1835, 820), "LIVE INCIDENT MAP", font=f_bold_md, fill=C_GREEN)
    draw.line([1835, 880, 1920, 930, 2030, 870], fill=C_BLUE, width=4)
    draw.line([1920, 930, 1990, 990], fill=C_RED, width=4)
    draw.ellipse([1915, 925, 1925, 935], fill=C_RED)

    draw.rectangle([2075, 810, 2325, 1010], fill=(30, 41, 59))
    draw.text((2085, 820), "RISK SCORE: 92/100", font=f_bold_lg, fill=C_RED)
    draw.text((2085, 850), "Deploy Hazmat Unit 4", font=f_bold_sm, fill=(255, 255, 255))
    draw.text((2085, 875), "Reroute via Sec Road 6", font=f_bold_sm, fill=(255, 255, 255))

    # Desktop Application sub-features grid
    draw_card([1825, 1025, 2060, 1150], bg=C_BLUE_LIGHT, border=C_BLUE_DARK, width=1)
    draw.text((1835, 1035), "OCR Scan Logbooks", font=f_bold_sm, fill=C_BLACK)
    draw.text((1835, 1060), "Real-time Monitoring", font=f_bold_sm, fill=C_BLUE_DARK)

    draw_card([2075, 1025, 2325, 1150], bg=C_BLUE_LIGHT, border=C_BLUE_DARK, width=1)
    draw.text((2085, 1035), "AI Handover Recommender", font=f_bold_sm, fill=C_BLACK)
    draw.text((2085, 1060), "Easy Data Migration", font=f_bold_sm, fill=C_BLUE_DARK)

    draw.text((1820, 1200), "Designed for Command Supervisors & Admin", font=f_bold_lg, fill=C_BLACK)
    draw.text((1820, 1235), "Complete control center overview with real-time AI dispatches", font=f_bold_sm, fill=C_GRAY_DARK)

    # -------------------------------------------------------------------------
    # 4. BOTTOM FOOTER BAR
    # -------------------------------------------------------------------------
    draw.rectangle([0, 1295, 2400, 1350], fill=C_BLUE_DARK)
    draw.text((780, 1308), "AI Disaster Command Center - @RMK Innovate Hackathon Idea Submission", font=f_bold_lg, fill=(255, 255, 255))
    draw.text((2340, 1308), "2", font=f_bold_lg, fill=(255, 255, 255))

    # Save output image
    output_path = r"C:\Users\hp\.gemini\antigravity-ide\brain\c8a29d54-247d-4ba7-a392-d2cc74303edc\sih_presentation_slide_2_1789451011408.jpg"
    img.save(output_path, quality=95)
    print(f"Slide 2 BOLD Image generated successfully at {output_path}")

if __name__ == "__main__":
    generate_slide_2_bold()
