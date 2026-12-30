import os
from PIL import Image, ImageDraw, ImageFont

def generate_slide_3_bold():
    # 16:9 Widescreen ultra high-resolution canvas
    W, H = 2400, 1350
    img = Image.new('RGB', (W, H), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)

    # Fonts - ALL BOLD fonts for maximum legibility!
    font_dir = "C:/Windows/Fonts/"
    f_title = ImageFont.truetype(font_dir + "arialbd.ttf", 52)
    f_header = ImageFont.truetype(font_dir + "arialbd.ttf", 26)
    f_sub_header = ImageFont.truetype(font_dir + "arialbd.ttf", 22)
    f_bold_lg = ImageFont.truetype(font_dir + "arialbd.ttf", 19)
    f_bold_md = ImageFont.truetype(font_dir + "arialbd.ttf", 17)
    f_bold_sm = ImageFont.truetype(font_dir + "arialbd.ttf", 15)

    # Colors - Strong contrast dark blacks, dark blues, deep reds, crisp whites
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

    # Helper function for cards with crisp dark borders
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
    draw.text((920, 15), "TECHNICAL APPROACH", font=f_title, fill=C_BLACK)

    # Top Right Event Badge
    draw.ellipse([2120, 12, 2360, 75], fill=(236, 253, 245), outline=C_GREEN_DARK, width=3)
    draw.text((2138, 24), "RMK INNOVATE", font=f_bold_md, fill=C_GREEN_DARK)
    draw.text((2175, 46), "2026", font=f_bold_md, fill=C_GREEN_DARK)

    # -------------------------------------------------------------------------
    # 2. BOX 1: BACKEND ARCHITECTURE (Top-Left, w=690, h=820)
    # -------------------------------------------------------------------------
    bx1 = [40, 85, 730, 915]
    draw_card(bx1, bg=(255, 255, 255), border=C_BLACK, width=3)

    # Header Banner
    draw.rounded_rectangle([40, 85, 730, 140], radius=10, fill=C_BLACK)
    draw.text((210, 98), "BACKEND ARCHITECTURE", font=f_header, fill=(255, 255, 255))
    draw.ellipse([165, 98, 195, 128], fill=C_BLUE)
    draw.text((174, 102), "4", font=f_bold_md, fill=(255, 255, 255))

    # Left Blue Vertical Bar: Docker Container
    draw.rounded_rectangle([52, 150, 118, 830], radius=8, fill=C_BLUE_DARK)
    
    # Draw vertical letter text for DOCKER CONTAINER cleanly
    doc_chars = ["D","O","C","K","E","R","","C","O","N","T","A","I","N","E","R"]
    for i, char in enumerate(doc_chars):
        if char:
            draw.text((75, 165 + i * 18), char, font=f_bold_sm, fill=(255, 255, 255))

    # Docker Icons / Badges inside Left Pillar
    draw.rounded_rectangle([56, 480, 114, 565], radius=6, fill=(255, 255, 255), outline=C_BLACK, width=2)
    draw.text((60, 488), "Real-time", font=f_bold_sm, fill=C_BLACK)
    draw.text((60, 508), "stream", font=f_bold_sm, fill=C_BLACK)
    draw.text((60, 528), "process", font=f_bold_sm, fill=C_BLACK)

    draw.rounded_rectangle([56, 680, 114, 755], radius=6, fill=(255, 255, 255), outline=C_BLACK, width=2)
    draw.text((60, 692), "Search &", font=f_bold_sm, fill=C_BLACK)
    draw.text((60, 715), "Analytics", font=f_bold_sm, fill=C_BLACK)

    # Sub-box: Local / Cloud DB (Top)
    draw_card([128, 150, 580, 240], bg=C_BLUE_LIGHT, border=C_BLUE_DARK, width=2)
    draw.text((280, 156), "Local / Cloud DB", font=f_bold_lg, fill=C_BLUE_DARK)
    # DB Badges
    draw_card([138, 185, 340, 232], bg=(255, 255, 255), border=C_BORDER_DARK, width=2)
    draw.text((148, 190), "Timescale DB", font=f_bold_md, fill=C_BLACK)
    draw.text((148, 210), "IoT Telemetry Data", font=f_bold_sm, fill=C_BLUE_DARK)

    draw_card([355, 185, 570, 232], bg=(255, 255, 255), border=C_BORDER_DARK, width=2)
    draw.text((365, 190), "PostgreSQL DB", font=f_bold_md, fill=C_BLACK)
    draw.text((365, 210), "Relational Data (M/S)", font=f_bold_sm, fill=C_BLUE_DARK)

    # Center Sub-box: ERP / General Server (Nginx)
    draw_card([128, 250, 580, 450], bg=C_GRAY_LIGHT, border=C_BORDER_DARK, width=2)
    draw.text((140, 258), "Storing processed data", font=f_bold_md, fill=C_GRAY_DARK)
    
    # Emergency Dispatch Server Pill
    draw.rounded_rectangle([230, 255, 475, 295], radius=6, fill=(254, 243, 199), outline=C_ORANGE_DARK, width=2)
    draw.text((240, 265), "Emergency Dispatch Server", font=f_bold_md, fill=C_ORANGE_DARK)
    draw.rounded_rectangle([485, 255, 520, 295], radius=6, fill=C_GREEN_DARK)
    draw.text((495, 265), "N", font=f_bold_lg, fill=(255, 255, 255)) # Nginx icon

    # IoT Service & AI Service boxes
    draw_card([140, 308, 330, 355], bg=(255, 255, 255), border=C_BORDER_DARK, width=2)
    draw.text((150, 320), "IOT Service", font=f_bold_md, fill=C_BLACK)
    draw.text((285, 320), "Py", font=f_bold_lg, fill=C_BLUE_DARK)

    draw_card([355, 308, 568, 355], bg=(255, 255, 255), border=C_BORDER_DARK, width=2)
    draw.text((365, 320), "AI Service", font=f_bold_md, fill=C_ORANGE_DARK)
    draw.text((475, 320), "FastAPI", font=f_bold_sm, fill=C_BLACK)

    draw.text((160, 362), "Produced data consumed by various services", font=f_bold_sm, fill=C_GRAY_DARK)

    # Kafka - Message Bus
    draw_card([140, 385, 568, 420], bg=C_BLUE_LIGHT, border=C_BLUE_DARK, width=2)
    draw.text((250, 393), "Kafka - Message Bus", font=f_bold_lg, fill=C_BLUE_DARK)

    # Zookeeper & Gateway
    draw.text((310, 424), "Zookeeper", font=f_bold_md, fill=C_BLACK)

    # IoT Gateway Service Box
    draw_card([128, 460, 580, 515], bg=(255, 255, 255), border=C_GREEN_DARK, width=2)
    draw.text((135, 475), "Data from IoT Pipeline ->", font=f_bold_sm, fill=C_GRAY_DARK)
    draw.text((330, 475), "IOT Gateway Service", font=f_bold_md, fill=C_GREEN_DARK)
    draw.rounded_rectangle([530, 468, 568, 508], radius=6, fill=C_GREEN_DARK)
    draw.text((542, 475), "N", font=f_bold_lg, fill=(255, 255, 255))

    # Sub-box: File System
    draw_card([128, 530, 580, 615], bg=C_GRAY_LIGHT, border=C_BORDER_DARK, width=2)
    draw.text((260, 540), "File System", font=f_bold_lg, fill=C_BLACK)
    draw.text((140, 565), "File server to store map layers, disaster reports", font=f_bold_sm, fill=C_BLACK)
    draw.text((165, 585), "and manage all emergency attachments securely", font=f_bold_sm, fill=C_BLACK)

    # Right Blue Vertical Pillar: API GATEWAY
    draw.rounded_rectangle([595, 150, 715, 830], radius=8, fill=C_BLUE_DARK)

    # API Badges inside Right Pillar
    api_items = [
        ("Data Privacy", "& Security"),
        ("Migration using", "Data Mapping"),
        ("Zero Trust", "Ideology"),
        ("Data Encryption", "& Hashing"),
        ("Google Translation", "API (Multi-lang)")
    ]
    for i, (t1, t2) in enumerate(api_items):
        draw.rounded_rectangle([600, 165 + i * 132, 710, 235 + i * 132], radius=6, fill=(255, 255, 255), outline=C_BLACK, width=2)
        draw.text((605, 175 + i * 132), t1, font=f_bold_sm, fill=C_BLACK)
        draw.text((605, 198 + i * 132), t2, font=f_bold_sm, fill=C_BLACK)

    # Bottom SOA Banner inside Box 1
    draw.text((55, 845), "We use SOA architecture for flexible and efficient integration, making it", font=f_bold_md, fill=C_BLACK)
    draw.text((55, 875), "perfect for disaster emergency management. *Can be deployed in cloud with ease", font=f_bold_sm, fill=C_GRAY_DARK)

    # -------------------------------------------------------------------------
    # 3. BOX 2: ADMIN / DISASTER COMMANDER (Top-Middle, w=710, h=390)
    # -------------------------------------------------------------------------
    bx2 = [750, 85, 1470, 485]
    draw_card(bx2, bg=(255, 255, 255), border=C_BLACK, width=3)

    # Admin Header Pill
    draw_pill(1060, 95, "ADMIN", bg=C_BLUE_DARK)
    draw.text((780, 140), "Efficient Task Handling with Web App for Admin", font=f_header, fill=C_BLACK)

    # Admin Features 4-Grid
    feats_admin = [
        ("Easy mapping using Data Mapping", "Incident & GIS mapping"),
        ("Real-Time Critical Issue Alerts", "Red alert triangle"),
        ("Centralized Rescuer & Worker Mgmt", "Team dispatches"),
        ("Verification of NDRF / Govt Submission", "Regulatory verification")
    ]
    for i, (f_head, f_sub_t) in enumerate(feats_admin):
        col = i % 2
        row = i // 2
        draw_card([770 + col * 340, 180 + row * 75, 1095 + col * 340, 245 + row * 75], bg=C_BLUE_LIGHT, border=C_BLUE_DARK, width=2)
        draw.text((780 + col * 340, 188 + row * 75), f_head, font=f_bold_md, fill=C_BLACK)
        draw.text((780 + col * 340, 215 + row * 75), f_sub_t, font=f_bold_sm, fill=C_BLUE_DARK)

    # Bottom 3 Sub-panels in Box 2
    # SMP / EOP Digitalization
    draw_card([770, 340, 990, 465], bg=(254, 243, 199), border=C_ORANGE_DARK, width=2)
    draw.text((780, 350), "EOP Digitalization", font=f_bold_lg, fill=C_ORANGE_DARK)
    draw.text((780, 380), "Emergency Operations Plan", font=f_bold_sm, fill=C_BLACK)
    draw.text((780, 402), "ensures compliance with", font=f_bold_sm, fill=C_BLACK)
    draw.text((780, 424), "safety regulations", font=f_bold_sm, fill=C_BLACK)

    # Manual Logs
    draw_card([1010, 340, 1220, 465], bg=C_GRAY_LIGHT, border=C_BORDER_DARK, width=2)
    draw.text((1020, 350), "Manual Logs", font=f_bold_lg, fill=C_BLACK)
    draw.text((1020, 380), "Log books track daily", font=f_bold_sm, fill=C_BLACK)
    draw.text((1020, 402), "dispatches and record", font=f_bold_sm, fill=C_BLACK)
    draw.text((1020, 424), "important emergency events", font=f_bold_sm, fill=C_BLACK)

    # OCR Automated Text Extraction
    draw_card([1240, 340, 1450, 465], bg=C_BLUE_LIGHT, border=C_BLUE_DARK, width=2)
    draw.text((1290, 350), "OCR", font=f_header, fill=C_BLUE_DARK)
    draw.text((1250, 382), "Automated Text Extraction", font=f_bold_sm, fill=C_BLACK)
    draw.text((1260, 410), "Converted to digital forms", font=f_bold_sm, fill=C_BLUE_DARK)

    # -------------------------------------------------------------------------
    # 4. BOX 3: SHIFT SUPERVISOR / COMMAND APP (Top-Right, w=860, h=540)
    # -------------------------------------------------------------------------
    bx3 = [1490, 85, 2360, 635]
    draw_card(bx3, bg=(255, 255, 255), border=C_BLACK, width=3)

    # Pill
    draw_pill(1860, 95, "INCIDENT COMMANDER", bg=C_BLACK)
    draw.text((1700, 140), "Web/Desktop App Cross-Platform", font=f_header, fill=C_BLACK)

    # Tech Stack Badges Row
    techs_web = ["React.js", "Shadcn UI", "TypeScript", "Redux", "Vite", "Socket.io"]
    for i, t_name in enumerate(techs_web):
        draw_card([1520 + i * 135, 182, 1645 + i * 135, 222], bg=C_BLUE_LIGHT, border=C_BLUE_DARK, width=2)
        draw.text((1530 + i * 135, 194), t_name, font=f_bold_md, fill=C_BLUE_DARK)

    # Desktop Mockup Panel (Left inside Box 3)
    draw_card([1510, 240, 1920, 615], bg=(15, 23, 42), border=C_BLUE_DARK, width=3) # Dark mode UI window
    draw.rectangle([1510, 240, 1920, 275], fill=(30, 41, 59))
    draw.ellipse([1525, 252, 1537, 264], fill=C_RED)
    draw.ellipse([1545, 252, 1557, 264], fill=C_ORANGE_DARK)
    draw.ellipse([1565, 252, 1577, 264], fill=C_GREEN)
    draw.text((1600, 248), "AI Disaster Command Dashboard", font=f_bold_md, fill=(255, 255, 255))

    # Inner Dashboard Elements
    draw.rectangle([1520, 285, 1710, 480], fill=(30, 41, 59)) # Map view mockup
    draw.text((1530, 292), "LIVE DISASTER MAP", font=f_bold_md, fill=C_GREEN)
    # Simulated Map Paths
    draw.line([1530, 350, 1600, 390, 1690, 340], fill=C_BLUE, width=4)
    draw.line([1600, 390, 1660, 440], fill=C_RED, width=4) # blocked road
    draw.ellipse([1595, 385, 1605, 395], fill=C_RED) # Incident marker
    draw.ellipse([1685, 335, 1695, 345], fill=C_GREEN) # Rescuer marker

    # Right side dashboard panel
    draw.rectangle([1720, 285, 1910, 480], fill=(30, 41, 59))
    draw.text((1725, 292), "RISK SCORE: 92/100", font=f_bold_lg, fill=C_RED)
    draw.text((1725, 320), "INCIDENT: Chemical Leak", font=f_bold_sm, fill=(255, 255, 255))
    draw.text((1725, 345), "RECOMMENDED ACTION:", font=f_bold_sm, fill=(245, 158, 11))
    draw.text((1725, 365), "Deploy Hazmat Unit 4", font=f_bold_sm, fill=(255, 255, 255))
    draw.text((1725, 385), "Reroute via Sec Road 6", font=f_bold_sm, fill=(255, 255, 255))

    # Button mockup inside dashboard
    draw.rounded_rectangle([1520, 495, 1910, 545], radius=6, fill=C_RED)
    draw.text((1560, 510), "▶ START DEMO SCENARIO", font=f_bold_lg, fill=(255, 255, 255))

    draw.rounded_rectangle([1520, 555, 1910, 605], radius=6, fill=C_BLUE_DARK)
    draw.text((1545, 570), "SIMULATE ROAD BLOCKAGE", font=f_bold_lg, fill=(255, 255, 255))

    # Right Side Supervisor Features (inside Box 3)
    feats_sup = [
        ("Predictive Simulation Engine", "Real-time IoT & Hazard logs"),
        ("Commanders view/edit Round Plans", "Sector dispatch planning"),
        ("Commanders do Rescue Shift Allotment", "Resource management"),
        ("AI Assistant to assist Commander", "LangChain / Gemini agent"),
        ("Commanders approve & submit Hand-overs", "Audit compliance")
    ]
    for i, (st1, st2) in enumerate(feats_sup):
        draw_card([1935, 240 + i * 74, 2345, 305 + i * 74], bg=C_GRAY_LIGHT, border=C_BORDER_DARK, width=2)
        draw.text((1945, 248 + i * 74), st1, font=f_bold_md, fill=C_BLACK)
        draw.text((1945, 275 + i * 74), st2, font=f_bold_sm, fill=C_BLUE_DARK)

    # -------------------------------------------------------------------------
    # 5. BOX 4: DISASTER SECTORS / FIELD OPERATIONS (Center-Middle, w=710, h=290)
    # -------------------------------------------------------------------------
    bx4 = [750, 500, 1470, 785]
    draw_card(bx4, bg=(255, 255, 255), border=C_BLACK, width=3)

    draw.text((920, 508), "DISASTER INCIDENT SECTORS", font=f_header, fill=C_BLACK)
    draw.text((770, 540), "Disaster regions are split into sections (Section-1 to Section-n) consisting of a supervisor", font=f_bold_md, fill=C_BLACK)
    draw.text((770, 562), "and set of field responders for smooth flow of operation and safety.", font=f_bold_md, fill=C_BLACK)

    # Section Flow Badges
    draw_card([770, 595, 920, 645], bg=C_BLUE_LIGHT, border=C_BLUE_DARK, width=2)
    draw.text((800, 610), "Section-1", font=f_bold_lg, fill=C_BLUE_DARK)

    draw_card([940, 595, 1090, 645], bg=C_BLUE_LIGHT, border=C_BLUE_DARK, width=2)
    draw.text((970, 610), "Section-n", font=f_bold_lg, fill=C_BLUE_DARK)

    draw_card([1110, 595, 1260, 645], bg=(254, 243, 199), border=C_ORANGE_DARK, width=2)
    draw.text((1125, 610), "Supervisor", font=f_bold_lg, fill=C_ORANGE_DARK)

    draw_card([1280, 595, 1440, 645], bg=C_RED_LIGHT, border=C_RED_DARK, width=2)
    draw.text((1305, 610), "Operators", font=f_bold_lg, fill=C_RED_DARK)

    # NDRF Regulatory Submission Panel (Bottom inside Box 4)
    draw_card([770, 665, 1450, 768], bg=C_GRAY_LIGHT, border=C_BORDER_DARK, width=2)
    draw.ellipse([780, 688, 840, 748], fill=C_BLUE_DARK)
    draw.text((786, 706), "NDRF", font=f_bold_md, fill=(255, 255, 255))
    draw.text((850, 685), "NDRF / SDMA Authority", font=f_bold_lg, fill=C_BLACK)
    draw.text((850, 712), "Regulatory authority in India", font=f_bold_sm, fill=C_GRAY_DARK)

    draw.text((1075, 685), "NDRF Compliance Log Report", font=f_bold_md, fill=C_BLACK)
    draw.text((1075, 710), "Submission with Admin Verification", font=f_bold_sm, fill=C_BLUE_DARK)

    draw_card([1340, 680, 1440, 755], bg=C_RED_LIGHT, border=C_RED_DARK, width=2)
    draw.text((1346, 695), "Automatic", font=f_bold_md, fill=C_RED_DARK)
    draw.text((1346, 720), "PDF Report", font=f_bold_md, fill=C_RED_DARK)

    # -------------------------------------------------------------------------
    # 6. BOX 5: AI COMPONENTS (Bottom-Left, w=690, h=330)
    # -------------------------------------------------------------------------
    bx5 = [40, 935, 730, 1280]
    draw_card(bx5, bg=(255, 255, 255), border=C_BLACK, width=3)

    draw_pill(60, 945, "AI COMPONENTS", bg=C_BLACK)

    # Python / TensorFlow / Scikit-learn badges
    ai_techs = ["Python", "TensorFlow", "Scikit-Learn"]
    for i, a_t in enumerate(ai_techs):
        draw_card([60, 995 + i * 90, 175, 1065 + i * 90], bg=C_BLUE_LIGHT, border=C_BLUE_DARK, width=2)
        draw.text((70, 1018 + i * 90), a_t, font=f_bold_md, fill=C_BLUE_DARK)

    # Sub-card 1: AI-Powered Engine
    draw_card([190, 995, 715, 1120], bg=C_GRAY_LIGHT, border=C_BORDER_DARK, width=2)
    draw.text((205, 1005), "AI-powered Engine: Predicts casualty risk & hazard spread", font=f_bold_md, fill=C_BLACK)
    draw.text((205, 1038), "Forecasts emergency resource needs using real-time sensor data", font=f_bold_sm, fill=C_GRAY_DARK)

    # Sub-card 2: Decision Tree / Agent Algorithm
    draw_card([190, 1135, 715, 1265], bg=C_GRAY_LIGHT, border=C_BORDER_DARK, width=2)
    draw.text((205, 1145), "Decision Tree & Agentic AI: Recommends rescue team dispatches", font=f_bold_md, fill=C_BLACK)
    draw.text((205, 1178), "Optimizes worker dispatches based on log issues & proximity", font=f_bold_sm, fill=C_GRAY_DARK)

    # -------------------------------------------------------------------------
    # 7. BOX 6: IOT NODES & HAZARD SENSORS (Bottom-Center, w=710, h=480)
    # -------------------------------------------------------------------------
    bx6 = [750, 800, 1470, 1280]
    draw_card(bx6, bg=(255, 255, 255), border=C_BLACK, width=3)

    draw.text((850, 808), "Danger Detecting Nodes & Mesh Network", font=f_header, fill=C_BLACK)

    # ESP-WIFI-MESH Diagram Box
    draw_card([770, 845, 1060, 980], bg=C_BLUE_LIGHT, border=C_BLUE_DARK, width=2)
    draw.text((780, 855), "Node Deployment in Disaster Zone", font=f_bold_md, fill=C_BLACK)
    draw.rounded_rectangle([840, 888, 980, 932], radius=6, fill=C_BLUE_DARK)
    draw.text((850, 900), "ESP-WIFI-MESH", font=f_bold_md, fill=(255, 255, 255))
    draw.text((800, 948), "LoRaWAN Fallback Network", font=f_bold_sm, fill=C_BLUE_DARK)

    # Rescuer Smart Vest Panel
    draw_card([1075, 845, 1450, 980], bg=C_RED_LIGHT, border=C_RED_DARK, width=2)
    draw.text((1085, 855), "Safety Vest & Rescuer Sensors", font=f_bold_lg, fill=C_RED_DARK)
    draw.text((1085, 888), "Transmits SpO2, Heart Rate, Gas levels,", font=f_bold_sm, fill=C_BLACK)
    draw.text((1085, 910), "and fall detection data to nearest node", font=f_bold_sm, fill=C_BLACK)
    draw.text((1085, 932), "for continuous relay to command center", font=f_bold_sm, fill=C_BLACK)

    # Internet Direct vs Fallback Mesh Architecture
    draw_card([770, 995, 1450, 1110], bg=C_GRAY_LIGHT, border=C_BORDER_DARK, width=2)
    draw.text((1050, 1005), "E2E Encryption", font=f_bold_lg, fill=C_BLUE_DARK)

    # Internet Direct Path
    draw_card([785, 1030, 1090, 1095], bg=C_BLUE_LIGHT, border=C_BLUE_DARK, width=2)
    draw.text((795, 1040), "Internet - Data sent directly", font=f_bold_md, fill=C_BLACK)
    draw.text((840, 1065), "to the backend", font=f_bold_sm, fill=C_BLUE_DARK)

    # Fallback Path
    draw_card([1120, 1030, 1435, 1095], bg=C_RED_LIGHT, border=C_RED_DARK, width=2)
    draw.text((1130, 1040), "Fallback: No Internet", font=f_bold_lg, fill=C_RED_DARK)
    draw.text((1130, 1065), "Data routed via deployed nodes", font=f_bold_sm, fill=C_BLACK)

    # Zone Cutaway Visual representation
    draw_card([770, 1125, 1450, 1265], bg=(241, 245, 249), border=C_BORDER_DARK, width=2)
    draw.text((790, 1135), "Open Cast / Collapse Zone", font=f_bold_md, fill=C_BLACK)
    draw.text((1170, 1135), "Underground / Urban Flood Zone", font=f_bold_md, fill=C_BLACK)
    
    # Graphic representations
    draw.polygon([(790, 1250), (940, 1180), (1090, 1250)], fill=(203, 213, 225), outline=C_GRAY_DARK)
    draw.text((900, 1210), "Hazard Zone", font=f_bold_sm, fill=C_BLACK)

    draw.rectangle([1140, 1180, 1430, 1250], fill=(51, 65, 85))
    draw.text((1190, 1210), "Underground Mesh Nodes", font=f_bold_sm, fill=(255, 255, 255))

    # -------------------------------------------------------------------------
    # 8. BOX 7: FIELD OPERATORS MOBILE APP (Bottom-Right, w=860, h=615)
    # -------------------------------------------------------------------------
    bx7 = [1490, 650, 2360, 1280]
    draw_card(bx7, bg=(255, 255, 255), border=C_BLACK, width=3)

    draw_pill(1860, 660, "SHIFT OPERATORS", bg=C_BLACK)
    draw.text((1700, 700), "Mobile App Cross-Platform", font=f_header, fill=C_BLACK)

    # Tech Stack Badges
    techs_mob = ["SQLite", "Bloc", "Flutter", "iOS", "Android"]
    for i, m_t in enumerate(techs_mob):
        draw_card([1520 + i * 155, 740, 1660 + i * 155, 780], bg=C_BLUE_LIGHT, border=C_BLUE_DARK, width=2)
        draw.text((1535 + i * 155, 752), m_t, font=f_bold_md, fill=C_BLUE_DARK)

    # Phone Mockup (Left inside Box 7)
    draw_card([1510, 790, 1790, 1265], bg=(15, 23, 42), border=C_BLUE_DARK, width=3) # Smartphone frame
    draw.rounded_rectangle([1610, 800, 1690, 814], radius=6, fill=(51, 65, 85)) # Speaker notch
    
    # Phone Screen
    draw.rectangle([1525, 825, 1775, 1250], fill=(248, 250, 252))
    draw.rectangle([1525, 825, 1775, 870], fill=C_BLUE_DARK)
    draw.text((1550, 838), "Field Responder App", font=f_bold_md, fill=(255, 255, 255))

    # App Screen Items
    draw_card([1535, 885, 1765, 955], bg=(255, 255, 255), border=C_BORDER_DARK, width=2)
    draw.text((1545, 895), "ASSIGNED INCIDENT", font=f_bold_sm, fill=C_RED)
    draw.text((1545, 915), "Sector 4 Chemical Spill", font=f_bold_md, fill=C_BLACK)
    draw.text((1545, 935), "ETA: 4 mins | Direct Route", font=f_bold_sm, fill=C_GREEN_DARK)

    draw_card([1535, 970, 1765, 1035], bg=(255, 255, 255), border=C_BORDER_DARK, width=2)
    draw.text((1545, 980), "Safety Alerts", font=f_bold_md, fill=C_BLACK)
    draw.text((1545, 1005), "High toxic gas level detected", font=f_bold_sm, fill=C_RED_DARK)

    draw_card([1535, 1050, 1765, 1115], bg=(255, 255, 255), border=C_BORDER_DARK, width=2)
    draw.text((1545, 1060), "Equipment Check", font=f_bold_md, fill=C_BLACK)
    draw.text((1545, 1085), "Hazmat Suit Grade A Ready", font=f_bold_sm, fill=C_GREEN_DARK)

    draw.rounded_rectangle([1535, 1185, 1765, 1235], radius=8, fill=C_GREEN_DARK)
    draw.text((1555, 1200), "MARK ARRIVED AT SITE", font=f_bold_md, fill=(255, 255, 255))

    # Mobile App Features List (Right inside Box 7)
    feats_mob = [
        ("Quick summary of shifts, tasks, issues, and alerts", "Instant dispatches"),
        ("Log details about tasks during rescue rounds", "Real-time incident reporting"),
        ("Support for major Indian languages", "Hindi, Tamil, Telugu, Kannada, etc."),
        ("Smart voice controls for emergency dispatches", "Hands-free operation")
    ]
    for i, (m1, m2) in enumerate(feats_mob):
        draw_card([1815, 790 + i * 115, 2345, 890 + i * 115], bg=C_GRAY_LIGHT, border=C_BORDER_DARK, width=2)
        draw.text((1825, 805 + i * 115), m1, font=f_bold_md, fill=C_BLACK)
        draw.text((1825, 842 + i * 115), m2, font=f_bold_sm, fill=C_BLUE_DARK)

    # -------------------------------------------------------------------------
    # 9. BOTTOM FOOTER BAR
    # -------------------------------------------------------------------------
    draw.rectangle([0, 1295, 2400, 1350], fill=C_BLUE_DARK)
    draw.text((780, 1308), "CoalWorks / AI Disaster Command Center - @RMK Innovate Hackathon Idea Submission", font=f_bold_lg, fill=(255, 255, 255))
    draw.text((2340, 1308), "3", font=f_bold_lg, fill=(255, 255, 255))

    # Save output image
    output_path = r"C:\Users\hp\.gemini\antigravity-ide\brain\c8a29d54-247d-4ba7-a392-d2cc74303edc\rmk_slide_3_technical_approach_perfect_1789456799846.jpg"
    img.save(output_path, quality=95)
    print(f"Slide 3 BOLD Image generated successfully at {output_path}")

if __name__ == "__main__":
    generate_slide_3_bold()
