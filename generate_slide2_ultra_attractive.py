import os
import math
from PIL import Image, ImageDraw, ImageFont, ImageFilter

def generate_slide_2_ultra():
    # 16:9 Widescreen ultra high-resolution canvas
    W, H = 2400, 1350
    img = Image.new('RGB', (W, H), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)

    # Fonts - ALL BOLD heavy fonts for crystal clear legibility!
    font_dir = "C:/Windows/Fonts/"
    f_title = ImageFont.truetype(font_dir + "arialbd.ttf", 50)
    f_header = ImageFont.truetype(font_dir + "arialbd.ttf", 24)
    f_sub_header = ImageFont.truetype(font_dir + "arialbd.ttf", 20)
    f_bold_lg = ImageFont.truetype(font_dir + "arialbd.ttf", 18)
    f_bold_md = ImageFont.truetype(font_dir + "arialbd.ttf", 15)
    f_bold_sm = ImageFont.truetype(font_dir + "arialbd.ttf", 13)
    f_xs = ImageFont.truetype(font_dir + "arialbd.ttf", 11)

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
    C_BORDER_DARK = (30, 41, 59)
    C_PILL = (15, 23, 42)
    C_ORANGE = (245, 158, 11)
    C_ORANGE_DARK = (180, 83, 9)

    # Helper function for card with border
    def draw_card(rect, bg=C_GRAY_LIGHT, border=C_BORDER_DARK, radius=10, width=2):
        x1, y1, x2, y2 = rect
        draw.rounded_rectangle([x1, y1, x2, y2], radius=radius, fill=bg, outline=border, width=width)

    # Helper function for header pill
    def draw_pill(x, y, text, bg=C_PILL, text_color=(255, 255, 255)):
        bbox = f_bold_md.getbbox(text)
        w = bbox[2] - bbox[0] + 36
        h = 36
        draw.rounded_rectangle([x, y, x + w, y + h], radius=18, fill=bg)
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
    draw_pill(490, 85, "SOLUTION", bg=C_BLACK)

    # Solution Main Statement Paragraph
    draw.text((50, 135), "AI Disaster Command Center is an emergency response platform that combines App, Web,", font=f_sub_header, fill=C_BLACK)
    draw.text((50, 168), "and IoT for a faster, safer, and more efficient disaster management process.", font=f_sub_header, fill=C_BLACK)

    # 2 Columns of Bullets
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

    # 4 Bottom Feature Columns (y=745 to 1280) with Colored 3D Style Icons
    feats_standout = [
        ("Predictive Simulation & Analysis AI Engine", "Commanders can simulate disaster dispatches, estimate resource needs for better decisions.", (236, 72, 153), (251, 207, 232)), # Pink/Magenta
        ("Optimizing Workflows & Emergency Resources", "Our AI predicts hazards, plans dispatches, assigns tasks, optimizes emergency resources.", (225, 29, 72), (254, 205, 211)), # Red
        ("Cross-Platform Solution with Docker Integration", "Our Product ensures consistent performance and accessibility across different environments.", (37, 99, 235), (219, 234, 254)), # Blue
        ("Scalable IoT Deployment for Cross Validation", "Our IoT devices ensure safety and response efficiency, even if no internet connection.", (13, 148, 136), (204, 251, 241)) # Teal
    ]

    for i, (title, desc, accent_dark, accent_bg) in enumerate(feats_standout):
        x_left = 50 + i * 282
        draw_card([x_left, 745, x_left + 268, 1280], bg=C_GRAY_LIGHT, border=C_BORDER_DARK, width=2)
        
        # Icon Box Header
        draw_card([x_left + 15, 760, x_left + 75, 820], bg=accent_bg, border=accent_dark, width=2)
        
        # Draw 3D style icon inside icon box
        if i == 0: # 3D Analytics Cube
            draw.polygon([(x_left+45, 770), (x_left+62, 780), (x_left+45, 790), (x_left+28, 780)], fill=accent_dark)
            draw.polygon([(x_left+28, 780), (x_left+45, 790), (x_left+45, 810), (x_left+28, 800)], fill=(190, 24, 93))
            draw.polygon([(x_left+45, 790), (x_left+62, 780), (x_left+62, 800), (x_left+45, 810)], fill=(244, 114, 182))
        elif i == 1: # AI Brain Workflow
            draw.ellipse([x_left+25, 770, x_left+65, 810], fill=accent_dark)
            draw.ellipse([x_left+35, 780, x_left+55, 800], fill=(255, 255, 255))
            draw.line([x_left+30, 790, x_left+60, 790], fill=accent_dark, width=3)
        elif i == 2: # Docker Monitor
            draw.rectangle([x_left+25, 772, x_left+65, 800], fill=accent_dark)
            draw.rectangle([x_left+30, 777, x_left+60, 795], fill=(255, 255, 255))
            draw.polygon([(x_left+40, 800), (x_left+50, 800), (x_left+53, 812), (x_left+37, 812)], fill=accent_dark)
        else: # IoT Wireless Signal
            draw.ellipse([x_left+28, 773, x_left+62, 807], fill=accent_dark)
            draw.ellipse([x_left+38, 783, x_left+52, 797], fill=(255, 255, 255))
            draw.ellipse([x_left+42, 787, x_left+48, 793], fill=accent_dark)

        # Title formatting inside card
        words = title.split()
        t_lines = []
        cur_l = ""
        for w in words:
            if len(cur_l + " " + w) < 18:
                cur_l += (" " if cur_l else "") + w
            else:
                t_lines.append(cur_l)
                cur_l = w
        if cur_l:
            t_lines.append(cur_l)

        for idx_l, tl in enumerate(t_lines[:3]):
            draw.text((x_left + 12, 835 + idx_l * 24), tl, font=f_bold_md, fill=C_BLACK)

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
            draw.text((x_left + 12, 920 + idx_d * 22), dl, font=f_bold_sm, fill=C_GRAY_DARK)

    # -------------------------------------------------------------------------
    # 3. RIGHT HALF: PROTOTYPE SECTION (x=1200 to 2360)
    # -------------------------------------------------------------------------
    # Prototype Pill
    draw_pill(1200, 85, "PROTOTYPE", bg=C_BLACK)

    # Top Subtext Banner
    draw_card([1410, 85, 2360, 125], bg=C_BLUE_LIGHT, border=C_BLUE_DARK, width=2)
    draw.text((1425, 95), "We support 10+ languages with an easy UI/UX, hassle-free logging of dispatches using smart voice controls", font=f_bold_sm, fill=C_BLUE_DARK)

    # -------------------------------------------------------------------------
    # CARD 1: OPERATOR APP / FIELD RESPONDER APP (Top Left Prototype)
    # -------------------------------------------------------------------------
    draw_card([1200, 140, 1760, 690], bg=(255, 255, 255), border=C_BLACK, width=2)
    draw.text((1330, 150), "Operator / Responder App", font=f_header, fill=C_BLACK)
    
    # Realistic Smartphone Body
    draw_card([1218, 185, 1475, 675], bg=(15, 23, 42), border=C_BLUE_DARK, width=3, radius=24) # Dark glass frame
    draw.rounded_rectangle([1300, 192, 1390, 204], radius=6, fill=(51, 65, 85)) # Speaker notch
    
    # Phone Screen
    draw.rounded_rectangle([1228, 210, 1465, 665], radius=12, fill=(248, 250, 252))
    
    # App Header Bar
    draw.rectangle([1228, 210, 1465, 258], fill=C_BLUE_DARK)
    draw.text((1240, 222), "Field Responder Pro", font=f_bold_md, fill=(255, 255, 255))
    draw.ellipse([1435, 224, 1450, 239], fill=C_GREEN) # Live status dot

    # Incident SOS Card on Phone
    draw_card([1238, 268, 1455, 360], bg=(255, 255, 255), border=C_RED, width=2)
    draw.rounded_rectangle([1245, 275, 1340, 295], radius=4, fill=C_RED)
    draw.text((1252, 278), "CRITICAL SOS", font=f_xs, fill=(255, 255, 255))
    draw.text((1245, 302), "Sector 4 Chemical Spill", font=f_bold_sm, fill=C_BLACK)
    draw.text((1245, 325), "ETA: 4 mins | Direct Route", font=f_xs, fill=C_GREEN_DARK)

    # Voice Assistant Pill on Phone
    draw_card([1238, 372, 1455, 435], bg=C_BLUE_LIGHT, border=C_BLUE, width=1)
    draw.ellipse([1248, 385, 1280, 417], fill=C_BLUE)
    draw.text((1258, 393), "🎙️", font=f_bold_sm, fill=(255, 255, 255))
    draw.text((1290, 385), "Voice Dispatch", font=f_bold_sm, fill=C_BLACK)
    draw.text((1290, 408), "Speak to report hazard", font=f_xs, fill=C_BLUE_DARK)

    # Multi-language badge on Phone
    draw_card([1238, 448, 1455, 500], bg=(236, 253, 245), border=C_GREEN_DARK, width=1)
    draw.text((1248, 460), "🌐 Multi-Lang Support", font=f_bold_sm, fill=C_GREEN_DARK)
    draw.text((1248, 480), "Hindi, Tamil, Telugu, etc.", font=f_xs, fill=C_BLACK)

    # Big Green Action Button on Phone
    draw.rounded_rectangle([1238, 605, 1455, 650], radius=8, fill=C_GREEN_DARK)
    draw.text((1255, 620), "MARK ARRIVED AT SITE", font=f_bold_sm, fill=(255, 255, 255))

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

    # -------------------------------------------------------------------------
    # CARD 2: SAFETY NODES (Top Right Prototype) - REALISTIC HARDWARE BOARD
    # -------------------------------------------------------------------------
    draw_card([1790, 140, 2360, 690], bg=(255, 255, 255), border=C_BLACK, width=2)
    draw.text((1970, 150), "Safety Nodes", font=f_header, fill=C_BLACK)

    # REALISTIC HARDWARE CIRCUIT BOARD GRAPHIC (ESP32 Node Photo-style drawing)
    draw_card([1815, 190, 2335, 560], bg=(15, 23, 42), border=C_GREEN_DARK, width=3) # Outer enclosure box
    
    # Dark Green Printed Circuit Board (PCB)
    draw.rounded_rectangle([1835, 210, 2315, 540], radius=10, fill=(6, 78, 59), outline=(16, 185, 129), width=2)
    
    # PCB Trace Lines (Golden Copper Lines)
    for line_y in [260, 310, 360, 420, 480]:
        draw.line([1850, line_y, 2300, line_y], fill=(217, 119, 6), width=2)

    # ESP32 Microcontroller Metallic Shield Box
    draw_card([1855, 235, 2025, 430], bg=(148, 163, 184), border=(255, 255, 255), width=2)
    draw.rectangle([1865, 245, 2015, 420], fill=(203, 213, 225))
    draw.text((1875, 260), "ESP32", font=f_bold_lg, fill=C_BLACK)
    draw.text((1875, 288), "WROOM-32", font=f_bold_md, fill=C_BLUE_DARK)
    draw.text((1875, 320), "Wi-Fi Mesh", font=f_bold_sm, fill=C_BLACK)
    draw.text((1875, 345), "LoRaWAN 868", font=f_bold_sm, fill=C_BLACK)
    draw.text((1875, 370), "2.4GHz Antenna", font=f_bold_sm, fill=C_GREEN_DARK)

    # Hardware Components on Board:
    # 1. MQ-2 Gas Sensor Cylinder (Silver mesh head + blue base)
    draw.ellipse([2055, 235, 2155, 335], fill=(71, 85, 105), outline=(255, 255, 255), width=3)
    draw.ellipse([2070, 250, 2140, 320], fill=(226, 232, 240), outline=(100, 116, 139), width=2)
    draw.text((2078, 275), "GAS", font=f_bold_lg, fill=C_RED_DARK)

    # 2. DHT22 Temperature & Humidity Sensor (Blue slotted module)
    draw_card([2175, 235, 2295, 335], bg=C_BLUE, border=(255, 255, 255), width=2)
    for slot_y in range(250, 320, 12):
        draw.line([2185, slot_y, 2285, slot_y], fill=(255, 255, 255), width=2)
    draw.text((2190, 275), "TEMP / HUM", font=f_bold_sm, fill=(255, 255, 255))

    # 3. MPU6050 Motion / Gyroscope Sensor (Dark module)
    draw_card([2055, 365, 2295, 515], bg=(30, 41, 59), border=C_ORANGE, width=2)
    draw.text((2070, 380), "MPU-6050 GYRO / ACCEL", font=f_bold_sm, fill=C_ORANGE)
    draw.text((2070, 410), "Detects Structural Collapses", font=f_bold_sm, fill=(255, 255, 255))
    draw.text((2070, 435), "& Rescuer Fall Detection", font=f_bold_sm, fill=(255, 255, 255))
    
    # Glowing LED Status Lights
    draw.ellipse([1860, 455, 1885, 480], fill=C_RED) # Red power LED
    draw.text((1895, 460), "POWER", font=f_xs, fill=(255, 255, 255))

    draw.ellipse([1940, 455, 1965, 480], fill=C_GREEN) # Green mesh link LED
    draw.text((1975, 460), "MESH LINK", font=f_xs, fill=(255, 255, 255))

    # Subtext inside Card 2
    draw.text((1815, 575), "Spread across hazard & disaster zones", font=f_bold_lg, fill=C_BLACK)
    draw.text((1815, 610), "Health monitoring of responders • Instant location of gas leak & hazards", font=f_bold_sm, fill=C_GRAY_DARK)

    # -------------------------------------------------------------------------
    # CARD 3: SMART SAFETY VEST HARDWARE (Bottom Left Prototype)
    # -------------------------------------------------------------------------
    draw_card([1200, 710, 1760, 1280], bg=(255, 255, 255), border=C_BLACK, width=2)
    draw.text((1340, 720), "Safety Vest Hardware", font=f_header, fill=C_BLACK)

    # Vest visual mockup
    draw_card([1220, 765, 1740, 1200], bg=C_GRAY_LIGHT, border=C_BORDER_DARK, width=2)
    
    # Realistic Fluorescent Safety Vest (Yellow/Orange with Silver Reflective Stripes)
    draw.polygon([(1330, 780), (1450, 780), (1480, 840), (1480, 1150), (1300, 1150), (1300, 840)], fill=(250, 204, 21), outline=C_BLACK, width=3)
    
    # Reflective Silver Stripes
    draw.rectangle([1300, 900, 1480, 930], fill=(226, 232, 240), outline=C_BLACK, width=2)
    draw.rectangle([1300, 1020, 1480, 1050], fill=(226, 232, 240), outline=C_BLACK, width=2)
    
    draw.text((1340, 840), "SMART VEST", font=f_bold_lg, fill=C_BLACK)
    draw.text((1330, 955), "ESP32 Controller", font=f_bold_md, fill=C_BLACK)
    draw.text((1330, 980), "E2E Mesh Relay", font=f_bold_sm, fill=C_BLUE_DARK)

    # Sensors attached to vest
    draw_card([1495, 800, 1720, 870], bg=C_RED_LIGHT, border=C_RED_DARK, width=2)
    draw.text((1505, 815), "SpO2 & Pulse Sensor", font=f_bold_md, fill=C_RED_DARK)
    draw.text((1505, 840), "Real-time vitals", font=f_xs, fill=C_BLACK)

    draw_card([1495, 890, 1720, 960], bg=(254, 243, 199), border=C_ORANGE_DARK, width=2)
    draw.text((1505, 905), "Fall Detection Gyro", font=f_bold_md, fill=C_ORANGE_DARK)
    draw.text((1505, 930), "Man-down alert trigger", font=f_xs, fill=C_BLACK)

    draw_card([1495, 980, 1720, 1050], bg=C_BLUE_LIGHT, border=C_BLUE_DARK, width=2)
    draw.text((1505, 995), "Toxic Gas Detector", font=f_bold_md, fill=C_BLUE_DARK)
    draw.text((1505, 1020), "CO2, H2S, Smoke", font=f_xs, fill=C_BLACK)

    draw.text((1230, 1215), "IoT device for field responders included in the vest", font=f_bold_md, fill=C_BLACK)
    draw.text((1230, 1245), "Parameters: SpO2, Pulse, Fall detection, Gas monitoring", font=f_bold_sm, fill=C_GRAY_DARK)

    # -------------------------------------------------------------------------
    # CARD 4: COMMAND CENTER SUPERVISOR APP (Bottom Right Prototype)
    # -------------------------------------------------------------------------
    draw_card([1790, 710, 2360, 1280], bg=(255, 255, 255), border=C_BLACK, width=2)
    draw.text((1940, 720), "Supervisor App (Desktop)", font=f_header, fill=C_BLACK)

    # REALISTIC DUAL MONITOR DESKTOP MOCKUP
    draw_card([1810, 765, 2340, 1170], bg=(15, 23, 42), border=C_BLUE_DARK, width=3) # Desktop casing
    
    # Title Bar
    draw.rectangle([1810, 765, 2340, 800], fill=(30, 41, 59))
    draw.ellipse([1825, 775, 1837, 787], fill=C_RED)
    draw.ellipse([1845, 775, 1857, 787], fill=C_ORANGE)
    draw.ellipse([1865, 775, 1877, 787], fill=C_GREEN)
    draw.text((1910, 772), "AI Disaster Command Monitor — Master EOC View", font=f_bold_md, fill=(255, 255, 255))

    # Monitor 1 (Left Screen inside desktop window): Live Leaflet Disaster Map
    draw.rectangle([1825, 810, 2060, 1010], fill=(30, 41, 59), outline=C_BLUE, width=2)
    draw.text((1835, 820), "LIVE INCIDENT MAP", font=f_bold_md, fill=C_GREEN)
    draw.line([1835, 880, 1920, 930, 2030, 870], fill=C_BLUE, width=4) # Clear route
    draw.line([1920, 930, 1990, 990], fill=C_RED, width=4) # Blocked detour route
    draw.ellipse([1915, 925, 1925, 935], fill=C_RED) # Critical marker

    # Monitor 2 (Right Screen inside desktop window): Risk Score & Dispatches
    draw.rectangle([2075, 810, 2325, 1010], fill=(30, 41, 59), outline=C_RED, width=2)
    draw.text((2085, 820), "RISK SCORE: 92/100", font=f_bold_lg, fill=C_RED)
    draw.text((2085, 850), "Deploy Hazmat Unit 4", font=f_bold_sm, fill=(255, 255, 255))
    draw.text((2085, 875), "Reroute via Sec Road 6", font=f_bold_sm, fill=(255, 255, 255))
    draw.rounded_rectangle([2085, 950, 2315, 990], radius=6, fill=C_RED)
    draw.text((2110, 962), "AUTO DISPATCH ACTIVE", font=f_bold_sm, fill=(255, 255, 255))

    # Desktop Application Sub-features Grid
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
    print(f"Slide 2 ULTRA ATTRACTIVE Image generated successfully at {output_path}")

if __name__ == "__main__":
    generate_slide_2_ultra()
