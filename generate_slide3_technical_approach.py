import os
from PIL import Image, ImageDraw, ImageFont

def generate_slide_3():
    # 16:9 Widescreen high-resolution canvas
    W, H = 2400, 1350
    img = Image.new('RGB', (W, H), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)

    # Fonts
    font_dir = "C:/Windows/Fonts/"
    f_title = ImageFont.truetype(font_dir + "arialbd.ttf", 44)
    f_sub = ImageFont.truetype(font_dir + "arial.ttf", 22)
    f_header = ImageFont.truetype(font_dir + "arialbd.ttf", 22)
    f_bold = ImageFont.truetype(font_dir + "arialbd.ttf", 17)
    f_bold_sm = ImageFont.truetype(font_dir + "arialbd.ttf", 14)
    f_reg = ImageFont.truetype(font_dir + "arial.ttf", 15)
    f_sm = ImageFont.truetype(font_dir + "arial.ttf", 13)
    f_xs = ImageFont.truetype(font_dir + "arial.ttf", 11)

    # Colors
    C_BLACK = (15, 23, 42)
    C_BLUE_DARK = (29, 78, 216)
    C_BLUE = (37, 99, 235)
    C_BLUE_LIGHT = (239, 246, 255)
    C_GREEN = (16, 185, 129)
    C_RED = (225, 29, 72)
    C_RED_LIGHT = (254, 242, 242)
    C_GRAY = (100, 116, 139)
    C_GRAY_LIGHT = (248, 250, 252)
    C_BORDER = (203, 213, 225)
    C_PILL = (30, 41, 59)
    C_ORANGE = (245, 158, 11)

    # Helper function for rounded rectangles with borders
    def draw_card(rect, bg=C_GRAY_LIGHT, border=C_BORDER, radius=10, width=2):
        x1, y1, x2, y2 = rect
        draw.rounded_rectangle([x1, y1, x2, y2], radius=radius, fill=bg, outline=border, width=width)

    # Helper function for header pill
    def draw_pill(x, y, text, bg=C_PILL, text_color=(255, 255, 255)):
        bbox = f_bold_sm.getbbox(text)
        w = bbox[2] - bbox[0] + 30
        h = 32
        draw.rounded_rectangle([x, y, x + w, y + h], radius=16, fill=bg)
        draw.text((x + 15, y + 7), text, font=f_bold_sm, fill=text_color)

    # -------------------------------------------------------------------------
    # 1. TOP HEADER ROW
    # -------------------------------------------------------------------------
    # Top Left Brand Badge
    draw.ellipse([40, 25, 150, 65], fill=(241, 245, 249), outline=C_BLUE, width=2)
    draw.text((58, 35), "HexaHack", font=f_bold_sm, fill=C_BLUE_DARK)

    # Top Center Title
    draw.text((950, 20), "TECHNICAL APPROACH", font=f_title, fill=C_BLACK)

    # Top Right Event Badge
    draw.ellipse([2140, 15, 2350, 75], fill=(236, 253, 245), outline=C_GREEN, width=2)
    draw.text((2155, 26), "RMK INNOVATE", font=f_bold_sm, fill=(6, 95, 70))
    draw.text((2185, 46), "2026", font=f_bold_sm, fill=C_GREEN)

    # -------------------------------------------------------------------------
    # 2. BOX 1: BACKEND ARCHITECTURE (Top-Left, w=690, h=820)
    # -------------------------------------------------------------------------
    bx1 = [40, 95, 730, 915]
    draw_card(bx1, bg=(255, 255, 255), border=C_BLACK, width=2)

    # Header Banner
    draw.rounded_rectangle([40, 95, 730, 145], radius=10, fill=C_BLACK)
    draw.text((220, 107), "BACKEND ARCHITECTURE", font=f_header, fill=(255, 255, 255))
    draw.ellipse([185, 107, 210, 132], fill=C_BLUE)
    draw.text((192, 109), "4", font=f_bold_sm, fill=(255, 255, 255))

    # Left Blue Vertical Bar: Docker Container
    draw.rounded_rectangle([55, 160, 115, 840], radius=8, fill=C_BLUE)
    # Vertical Text for Docker Container
    txt_img = Image.new('RGBA', (450, 45), (255, 255, 255, 0))
    txt_draw = ImageDraw.Draw(txt_img)
    txt_draw.text((10, 8), "DOCKER CONTAINER", font=f_header, fill=(255, 255, 255))
    rotated = txt_img.rotate(90, expand=True)
    img.paste(rotated, (62, 280), rotated)

    # Docker Icons / Badges inside Left Pillar
    draw.rounded_rectangle([60, 480, 110, 560], radius=6, fill=(255, 255, 255))
    draw.text((64, 490), "Real-time", font=f_xs, fill=C_BLACK)
    draw.text((64, 505), "stream", font=f_xs, fill=C_BLACK)
    draw.text((64, 520), "processing", font=f_xs, fill=C_BLACK)

    draw.rounded_rectangle([60, 680, 110, 750], radius=6, fill=(255, 255, 255))
    draw.text((64, 690), "Search &", font=f_xs, fill=C_BLACK)
    draw.text((64, 705), "Analytics", font=f_xs, fill=C_BLACK)

    # Sub-box: Local / Cloud DB (Top)
    draw_card([130, 160, 580, 240], bg=C_BLUE_LIGHT, border=C_BLUE, width=1)
    draw.text((320, 165), "Local / Cloud DB", font=f_bold_sm, fill=C_BLUE_DARK)
    # DB Badges
    draw_card([145, 185, 330, 230], bg=(255, 255, 255), border=C_BORDER)
    draw.text((155, 190), "Timescale DB", font=f_bold_sm, fill=C_BLACK)
    draw.text((155, 210), "to store IoT data", font=f_xs, fill=C_GRAY)

    draw_card([355, 185, 565, 230], bg=(255, 255, 255), border=C_BORDER)
    draw.text((365, 190), "PostgreSQL DB", font=f_bold_sm, fill=C_BLACK)
    draw.text((365, 210), "Relational Data (Master/Slave)", font=f_xs, fill=C_GRAY)

    # Center Sub-box: ERP / General Server (Nginx)
    draw_card([130, 255, 580, 450], bg=C_GRAY_LIGHT, border=C_BORDER)
    draw.text((145, 265), "Storing processed data", font=f_sm, fill=C_GRAY)
    
    # Emergency Dispatch Server Pill
    draw.rounded_rectangle([250, 260, 470, 295], radius=6, fill=(254, 243, 199), outline=C_ORANGE, width=1)
    draw.text((260, 268), "Emergency Dispatch Server", font=f_bold_sm, fill=(180, 83, 9))
    draw.rounded_rectangle([480, 260, 510, 295], radius=6, fill=C_GREEN)
    draw.text((487, 268), "N", font=f_bold_sm, fill=(255, 255, 255)) # Nginx icon

    # IoT Service & AI Service boxes
    draw_card([145, 310, 320, 355], bg=(255, 255, 255), border=C_BORDER)
    draw.text((155, 322), "IOT Service", font=f_bold_sm, fill=C_BLACK)
    draw.text((275, 322), "Py", font=f_bold_sm, fill=C_BLUE)

    draw_card([355, 310, 565, 355], bg=(255, 255, 255), border=C_BORDER)
    draw.text((365, 322), "AI Service", font=f_bold_sm, fill=C_ORANGE)
    draw.text((485, 322), "FastAPI", font=f_xs, fill=C_BLACK)

    draw.text((180, 362), "Produced data consumed by various services", font=f_xs, fill=C_GRAY)

    # Kafka - Message Bus
    draw_card([145, 382, 565, 415], bg=C_BLUE_LIGHT, border=C_BLUE)
    draw.text((260, 390), "Kafka - Message Bus", font=f_bold_sm, fill=C_BLUE_DARK)

    # Zookeeper & Gateway
    draw.text((310, 420), "Zookeeper", font=f_bold_sm, fill=C_BLACK)

    # IoT Gateway Service Box
    draw_card([130, 460, 580, 510], bg=(255, 255, 255), border=C_GREEN, width=1)
    draw.text((145, 475), "Data from IoT Pipelined", font=f_sm, fill=C_GRAY)
    draw.text((310, 475), "IOT Gateway Service", font=f_bold_sm, fill=(6, 95, 70))
    draw.rounded_rectangle([530, 468, 565, 502], radius=6, fill=C_GREEN)
    draw.text((540, 475), "N", font=f_bold_sm, fill=(255, 255, 255))

    # Sub-box: File System
    draw_card([130, 530, 580, 610], bg=C_GRAY_LIGHT, border=C_BORDER)
    draw.text((260, 540), "File System", font=f_bold_sm, fill=C_BLACK)
    draw.text((150, 565), "File server to store map layers, disaster reports", font=f_xs, fill=C_GRAY)
    draw.text((180, 582), "and manage all emergency attachments securely", font=f_xs, fill=C_GRAY)

    # Right Blue Vertical Pillar: API GATEWAY
    draw.rounded_rectangle([600, 160, 715, 840], radius=8, fill=C_BLUE)

    # API Badges inside Right Pillar
    api_items = [
        ("Data Privacy", " & Security"),
        ("Migration using", "Data Mapping"),
        ("Zero Trust", "Ideology"),
        ("Data Encryption", "& Hashing"),
        ("Google Translation", "API (Multi-lang)")
    ]
    for i, (t1, t2) in enumerate(api_items):
        draw.rounded_rectangle([605, 175 + i * 130, 710, 240 + i * 130], radius=6, fill=(255, 255, 255))
        draw.text((610, 182 + i * 130), t1, font=f_xs, fill=C_BLACK)
        draw.text((610, 197 + i * 130), t2, font=f_xs, fill=C_BLACK)

    # Bottom SOA Banner inside Box 1
    draw.text((60, 850), "We use SOA architecture for flexible and efficient integration, making it", font=f_bold_sm, fill=C_BLACK)
    draw.text((60, 875), "perfect for disaster emergency management. *Can be deployed in cloud with ease", font=f_sm, fill=C_GRAY)

    # -------------------------------------------------------------------------
    # 3. BOX 2: ADMIN / DISASTER COMMANDER (Top-Middle, w=710, h=390)
    # -------------------------------------------------------------------------
    bx2 = [760, 95, 1470, 485]
    draw_card(bx2, bg=(255, 255, 255), border=C_BORDER, width=2)

    # Admin Header Pill
    draw_pill(1060, 105, "ADMIN", bg=C_BLUE_DARK)
    draw.text((800, 145), "Efficient Task Handling with Web App for Admin", font=f_header, fill=C_BLACK)

    # Admin Features 4-Grid
    feats_admin = [
        ("Easy mapping using Data Mapping", "Incident & GIS mapping"),
        ("Real-Time Critical Alerts for Issue Resolution", "Red alert triangle"),
        ("Centralized Rescuer & Worker Management", "Team dispatches"),
        ("Verification of NDRF / Govt Report submission", "Regulatory verification")
    ]
    for i, (f_head, f_sub_t) in enumerate(feats_admin):
        col = i % 2
        row = i // 2
        draw_card([780 + col * 335, 180 + row * 75, 1095 + col * 335, 245 + row * 75], bg=C_BLUE_LIGHT, border=C_BLUE)
        draw.text((790 + col * 335, 188 + row * 75), f_head[:30], font=f_bold_sm, fill=C_BLACK)
        if len(f_head) > 30:
            draw.text((790 + col * 335, 206 + row * 75), f_head[30:], font=f_bold_sm, fill=C_BLACK)
        draw.text((790 + col * 335, 224 + row * 75), f_sub_t, font=f_xs, fill=C_GRAY)

    # Bottom 3 Sub-panels in Box 2
    # SMP / EOP Digitalization
    draw_card([780, 340, 990, 465], bg=(254, 243, 199), border=C_ORANGE)
    draw.text((790, 350), "EOP Digitalization", font=f_bold_sm, fill=(180, 83, 9))
    draw.text((790, 375), "Emergency Operations Plan", font=f_xs, fill=C_BLACK)
    draw.text((790, 395), "ensures compliance with", font=f_xs, fill=C_BLACK)
    draw.text((790, 415), "safety regulations", font=f_xs, fill=C_BLACK)

    # Manual Logs
    draw_card([1010, 340, 1220, 465], bg=C_GRAY_LIGHT, border=C_BORDER)
    draw.text((1020, 350), "Manual Logs", font=f_bold_sm, fill=C_BLACK)
    draw.text((1020, 375), "Log books track daily", font=f_xs, fill=C_GRAY)
    draw.text((1020, 395), "dispatches and record", font=f_xs, fill=C_GRAY)
    draw.text((1020, 415), "important emergency events", font=f_xs, fill=C_GRAY)

    # OCR Automated Text Extraction
    draw_card([1240, 340, 1450, 465], bg=C_BLUE_LIGHT, border=C_BLUE)
    draw.text((1290, 350), "OCR", font=f_bold, fill=C_BLUE_DARK)
    draw.text((1250, 375), "Automated Text Extraction", font=f_xs, fill=C_BLACK)
    draw.text((1260, 400), "Converted to digital forms", font=f_xs, fill=C_GRAY)

    # -------------------------------------------------------------------------
    # 4. BOX 3: SHIFT SUPERVISOR / COMMAND APP (Top-Right, w=860, h=540)
    # -------------------------------------------------------------------------
    bx3 = [1500, 95, 2360, 635]
    draw_card(bx3, bg=(255, 255, 255), border=C_BORDER, width=2)

    # Pill
    draw_pill(1860, 105, "INCIDENT COMMANDER", bg=C_BLACK)
    draw.text((1720, 145), "Web/Desktop App Cross-Platform", font=f_header, fill=C_BLACK)

    # Tech Stack Badges Row
    techs_web = ["React.js", "Shadcn UI", "TypeScript", "Redux", "Vite", "Socket.io"]
    for i, t_name in enumerate(techs_web):
        draw_card([1550 + i * 130, 185, 1665 + i * 130, 220], bg=C_BLUE_LIGHT, border=C_BLUE)
        draw.text((1560 + i * 130, 195), t_name, font=f_bold_sm, fill=C_BLUE_DARK)

    # Desktop Mockup Panel (Left inside Box 3)
    draw_card([1530, 240, 1920, 615], bg=(15, 23, 42), border=C_BLUE, width=2) # Dark mode UI window
    draw.rectangle([1530, 240, 1920, 270], fill=(30, 41, 59))
    draw.ellipse([1545, 250, 1557, 262], fill=C_RED)
    draw.ellipse([1565, 250, 1577, 262], fill=C_ORANGE)
    draw.ellipse([1585, 250, 1597, 262], fill=C_GREEN)
    draw.text((1620, 248), "AI Disaster Command Dashboard", font=f_xs, fill=(255, 255, 255))

    # Inner Dashboard Elements
    draw.rectangle([1540, 280, 1720, 480], fill=(30, 41, 59)) # Map view mockup
    draw.text((1550, 290), "LIVE DISASTER MAP", font=f_xs, fill=C_GREEN)
    # Simulated Map Paths
    draw.line([1550, 350, 1620, 390, 1700, 340], fill=C_BLUE, width=3)
    draw.line([1620, 390, 1680, 440], fill=C_RED, width=3) # blocked road
    draw.ellipse([1615, 385, 1625, 395], fill=C_RED) # Incident marker
    draw.ellipse([1695, 335, 1705, 345], fill=C_GREEN) # Rescuer marker

    # Right side dashboard panel
    draw.rectangle([1730, 280, 1910, 480], fill=(30, 41, 59))
    draw.text((1740, 290), "RISK SCORE: 92/100", font=f_bold_sm, fill=C_RED)
    draw.text((1740, 315), "INCIDENT: Chemical Leak", font=f_xs, fill=(255, 255, 255))
    draw.text((1740, 335), "RECOMMENDED ACTION:", font=f_xs, fill=C_ORANGE)
    draw.text((1740, 350), "Deploy Hazmat Unit 4", font=f_xs, fill=(255, 255, 255))
    draw.text((1740, 365), "Reroute via Sec Road 6", font=f_xs, fill=(255, 255, 255))

    # Button mockup inside dashboard
    draw.rounded_rectangle([1540, 500, 1910, 540], radius=6, fill=C_RED)
    draw.text((1600, 512), "▶ START DEMO SCENARIO", font=f_bold_sm, fill=(255, 255, 255))

    draw.rounded_rectangle([1540, 555, 1910, 595], radius=6, fill=C_BLUE)
    draw.text((1575, 567), "SIMULATE ROAD BLOCKAGE", font=f_bold_sm, fill=(255, 255, 255))

    # Right Side Supervisor Features (inside Box 3)
    feats_sup = [
        ("Predictive Simulation Engine", "Real-time IoT & Hazard logs"),
        ("Commanders view/edit Round Plans", "Sector dispatch planning"),
        ("Commanders do Rescue Shift Allotment", "Resource management"),
        ("AI powered assistant to assist Commander", "LangChain / Gemini agent"),
        ("Commanders approve & submit Shift-Handovers", "Audit compliance")
    ]
    for i, (st1, st2) in enumerate(feats_sup):
        draw_card([1940, 240 + i * 74, 2340, 305 + i * 74], bg=C_GRAY_LIGHT, border=C_BORDER)
        draw.text((1950, 250 + i * 74), st1, font=f_bold_sm, fill=C_BLACK)
        draw.text((1950, 275 + i * 74), st2, font=f_xs, fill=C_GRAY)

    # -------------------------------------------------------------------------
    # 5. BOX 4: DISASTER SECTORS / FIELD OPERATIONS (Center-Middle, w=710, h=290)
    # -------------------------------------------------------------------------
    bx4 = [760, 500, 1470, 785]
    draw_card(bx4, bg=(255, 255, 255), border=C_BLACK, width=2)

    draw.text((950, 510), "DISASTER INCIDENT SECTORS", font=f_header, fill=C_BLACK)
    draw.text((780, 540), "Disaster regions are split into sections (Section-1 to Section-n) consisting of a supervisor", font=f_bold_sm, fill=C_BLACK)
    draw.text((780, 560), "and set of field responders for smooth flow of operation and safety.", font=f_bold_sm, fill=C_BLACK)

    # Section Flow Badges
    draw_card([780, 595, 930, 645], bg=C_BLUE_LIGHT, border=C_BLUE)
    draw.text((815, 610), "Section-1", font=f_bold_sm, fill=C_BLUE_DARK)

    draw_card([950, 595, 1100, 645], bg=C_BLUE_LIGHT, border=C_BLUE)
    draw.text((985, 610), "Section-n", font=f_bold_sm, fill=C_BLUE_DARK)

    draw_card([1120, 595, 1270, 645], bg=(254, 243, 199), border=C_ORANGE)
    draw.text((1140, 610), "Supervisor", font=f_bold_sm, fill=(180, 83, 9))

    draw_card([1290, 595, 1440, 645], bg=C_RED_LIGHT, border=C_RED)
    draw.text((1315, 610), "Operators", font=f_bold_sm, fill=C_RED)

    # NDRF Regulatory Submission Panel (Bottom inside Box 4)
    draw_card([780, 665, 1450, 765], bg=C_GRAY_LIGHT, border=C_BORDER)
    draw.ellipse([790, 690, 840, 740], fill=C_BLUE)
    draw.text((798, 707), "NDRF", font=f_bold_sm, fill=(255, 255, 255))
    draw.text((855, 680), "NDRF / SDMA", font=f_bold_sm, fill=C_BLACK)
    draw.text((855, 700), "Regulatory authority of disaster management in India", font=f_xs, fill=C_GRAY)

    draw.text((1110, 690), "NDRF Compliance Log Report Submission", font=f_bold_sm, fill=C_BLACK)
    draw.text((1110, 712), "with Admin Verification", font=f_xs, fill=C_GRAY)

    draw_card([1340, 685, 1435, 745], bg=C_RED_LIGHT, border=C_RED)
    draw.text((1350, 695), "Automatic", font=f_bold_sm, fill=C_RED)
    draw.text((1350, 715), "PDF Report", font=f_bold_sm, fill=C_RED)

    # -------------------------------------------------------------------------
    # 6. BOX 5: AI COMPONENTS (Bottom-Left, w=690, h=330)
    # -------------------------------------------------------------------------
    bx5 = [40, 935, 730, 1280]
    draw_card(bx5, bg=(255, 255, 255), border=C_BORDER, width=2)

    draw_pill(60, 945, "AI COMPONENTS", bg=C_BLACK)

    # Python / TensorFlow / Scikit-learn badges
    ai_techs = ["Python", "TensorFlow", "Scikit-Learn"]
    for i, a_t in enumerate(ai_techs):
        draw_card([60, 990 + i * 90, 170, 1060 + i * 90], bg=C_BLUE_LIGHT, border=C_BLUE)
        draw.text((70, 1015 + i * 90), a_t, font=f_bold_sm, fill=C_BLUE_DARK)

    # Sub-card 1: AI-Powered Engine
    draw_card([185, 990, 710, 1120], bg=C_GRAY_LIGHT, border=C_BORDER)
    draw.text((200, 1000), "AI-powered engine - Predicts casualty risk & hazard spread", font=f_bold_sm, fill=C_BLACK)
    draw.text((200, 1030), "Forecasts emergency resource needs using real-time sensor & weather data", font=f_sm, fill=C_GRAY)

    # Sub-card 2: Decision Tree / Agent Algorithm
    draw_card([185, 1135, 710, 1265], bg=C_GRAY_LIGHT, border=C_BORDER)
    draw.text((200, 1145), "Decision Tree & Agentic AI algorithm - Recommends rescue teams", font=f_bold_sm, fill=C_BLACK)
    draw.text((200, 1175), "Optimizes worker & team dispatches based on log issues & proximity", font=f_sm, fill=C_GRAY)

    # -------------------------------------------------------------------------
    # 7. BOX 6: IOT NODES & HAZARD SENSORS (Bottom-Center, w=710, h=480)
    # -------------------------------------------------------------------------
    bx6 = [760, 800, 1470, 1280]
    draw_card(bx6, bg=(255, 255, 255), border=C_BORDER, width=2)

    draw.text((870, 810), "Danger Detecting Nodes & Mesh Network", font=f_header, fill=C_BLACK)

    # ESP-WIFI-MESH Diagram Box
    draw_card([780, 850, 1050, 980], bg=C_BLUE_LIGHT, border=C_BLUE)
    draw.text((830, 860), "Node Deployment in Mines / Disaster Zone", font=f_bold_sm, fill=C_BLACK)
    draw.rounded_rectangle([860, 890, 970, 930], radius=6, fill=C_BLUE)
    draw.text((870, 902), "ESP-WIFI-MESH", font=f_bold_sm, fill=(255, 255, 255))
    draw.text((830, 945), "LoRaWAN Fallback Network", font=f_xs, fill=C_GRAY)

    # Rescuer Smart Vest Panel
    draw_card([1070, 850, 1450, 980], bg=(254, 242, 242), border=C_RED)
    draw.text((1085, 860), "Safety Vest & Rescuer Sensors", font=f_bold_sm, fill=C_RED)
    draw.text((1085, 890), "Transmits SpO2, Heart Rate, Gas levels,", font=f_xs, fill=C_BLACK)
    draw.text((1085, 910), "and fall detection data to the nearest node", font=f_xs, fill=C_BLACK)
    draw.text((1085, 930), "for continuous relay to command center", font=f_xs, fill=C_BLACK)

    # Internet Direct vs Fallback Mesh Architecture
    draw_card([780, 1000, 1450, 1110], bg=C_GRAY_LIGHT, border=C_BORDER)
    draw.text((1060, 1010), "E2E Encryption", font=f_bold_sm, fill=C_BLUE_DARK)

    # Internet Direct Path
    draw_card([800, 1035, 1100, 1095], bg=C_BLUE_LIGHT, border=C_BLUE)
    draw.text((810, 1045), "Internet - Data sent directly", font=f_bold_sm, fill=C_BLACK)
    draw.text((850, 1068), "to the backend", font=f_xs, fill=C_GRAY)

    # Fallback Path
    draw_card([1130, 1035, 1430, 1095], bg=C_RED_LIGHT, border=C_RED)
    draw.text((1140, 1045), "Fallback: No Internet", font=f_bold_sm, fill=C_RED)
    draw.text((1140, 1068), "Data routed via deployed nodes", font=f_xs, fill=C_BLACK)

    # Zone Cutaway Visual representation
    draw_card([780, 1125, 1450, 1265], bg=(241, 245, 249), border=C_BORDER)
    draw.text((800, 1135), "Open Cast / Collapse Zone", font=f_bold_sm, fill=C_BLACK)
    draw.text((1180, 1135), "Underground / Urban Flood Zone", font=f_bold_sm, fill=C_BLACK)
    
    # Graphic representations
    draw.polygon([(800, 1250), (950, 1180), (1100, 1250)], fill=(203, 213, 225), outline=C_GRAY)
    draw.text((910, 1210), "Hazard Zone", font=f_xs, fill=C_BLACK)

    draw.rectangle([1150, 1180, 1430, 1250], fill=(51, 65, 85))
    draw.text((1220, 1210), "Underground Mesh Nodes", font=f_xs, fill=(255, 255, 255))

    # -------------------------------------------------------------------------
    # 8. BOX 7: FIELD OPERATORS MOBILE APP (Bottom-Right, w=860, h=615)
    # -------------------------------------------------------------------------
    bx7 = [1500, 650, 2360, 1280]
    draw_card(bx7, bg=(255, 255, 255), border=C_BORDER, width=2)

    draw_pill(1860, 660, "SHIFT OPERATORS", bg=C_BLACK)
    draw.text((1720, 700), "Mobile App Cross-Platform", font=f_header, fill=C_BLACK)

    # Tech Stack Badges
    techs_mob = ["SQLite", "Bloc", "Flutter", "iOS", "Android"]
    for i, m_t in enumerate(techs_mob):
        draw_card([1550 + i * 150, 740, 1680 + i * 150, 775], bg=C_BLUE_LIGHT, border=C_BLUE)
        draw.text((1560 + i * 150, 750), m_t, font=f_bold_sm, fill=C_BLUE_DARK)

    # Phone Mockup (Left inside Box 7)
    draw_card([1530, 790, 1800, 1260], bg=(15, 23, 42), border=C_BLUE, width=3) # Smartphone frame
    draw.rounded_rectangle([1630, 800, 1700, 812], radius=6, fill=(51, 65, 85)) # Speaker notch
    
    # Phone Screen
    draw.rectangle([1545, 825, 1785, 1245], fill=(248, 250, 252))
    draw.rectangle([1545, 825, 1785, 865], fill=C_BLUE_DARK)
    draw.text((1560, 838), "Field Responder", font=f_bold_sm, fill=(255, 255, 255))

    # App Screen Items
    draw_card([1555, 880, 1775, 950], bg=(255, 255, 255), border=C_BORDER)
    draw.text((1565, 890), "ASSIGNED INCIDENT", font=f_xs, fill=C_RED)
    draw.text((1565, 910), "Sector 4 Chemical Spill", font=f_bold_sm, fill=C_BLACK)
    draw.text((1565, 930), "ETA: 4 mins | Direct Route", font=f_xs, fill=C_GREEN)

    draw_card([1555, 965, 1775, 1030], bg=(255, 255, 255), border=C_BORDER)
    draw.text((1565, 975), "Safety Alerts", font=f_bold_sm, fill=C_BLACK)
    draw.text((1565, 995), "High toxic gas level detected", font=f_xs, fill=C_GRAY)

    draw_card([1555, 1045, 1775, 1110], bg=(255, 255, 255), border=C_BORDER)
    draw.text((1565, 1055), "Equipment Check", font=f_bold_sm, fill=C_BLACK)
    draw.text((1565, 1075), "Hazmat Suit Grade A Ready", font=f_xs, fill=C_GREEN)

    draw.rounded_rectangle([1555, 1180, 1775, 1230], radius=8, fill=C_GREEN)
    draw.text((1590, 1195), "MARK ARRIVED AT SITE", font=f_bold_sm, fill=(255, 255, 255))

    # Mobile App Features List (Right inside Box 7)
    feats_mob = [
        ("Quick summary of shifts, tasks, issues, and alerts", "Instant dashboard dispatches"),
        ("Log details about tasks, issues, alerts during rounds", "Real-time incident reporting"),
        ("Support for major Indian languages", "Hindi, Tamil, Telugu, Kannada, etc."),
        ("Smart voice controls for assistance", "Hands-free emergency operation")
    ]
    for i, (m1, m2) in enumerate(feats_mob):
        draw_card([1830, 790 + i * 115, 2340, 890 + i * 115], bg=C_GRAY_LIGHT, border=C_BORDER)
        draw.text((1845, 805 + i * 115), m1, font=f_bold_sm, fill=C_BLACK)
        draw.text((1845, 840 + i * 115), m2, font=f_sm, fill=C_GRAY)

    # -------------------------------------------------------------------------
    # 9. BOTTOM FOOTER BAR
    # -------------------------------------------------------------------------
    draw.rectangle([0, 1300, 2400, 1350], fill=C_BLUE_DARK)
    draw.text((850, 1312), "CoalWorks / AI Disaster Command Center - @RMK Innovate Hackathon Idea Submission", font=f_bold_sm, fill=(255, 255, 255))
    draw.text((2350, 1312), "3", font=f_bold, fill=(255, 255, 255))

    # Save output image
    output_path = r"C:\Users\hp\.gemini\antigravity-ide\brain\c8a29d54-247d-4ba7-a392-d2cc74303edc\rmk_slide_3_technical_approach_perfect_1789456799846.jpg"
    img.save(output_path, quality=95)
    print(f"Slide 3 Image generated successfully at {output_path}")

if __name__ == "__main__":
    generate_slide_3()
