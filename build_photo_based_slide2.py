import os
from PIL import Image, ImageDraw, ImageFont

def build_photo_based_slide_2():
    src_path = r"C:\Users\hp\.gemini\antigravity-ide\brain\c8a29d54-247d-4ba7-a392-d2cc74303edc\.user_uploaded\media_1789467803166.png"
    img_src = Image.open(src_path)
    
    # Resize to high resolution canvas 2400x1350
    W, H = 2400, 1350
    slide_hd = img_src.resize((W, H), Image.Resampling.LANCZOS)
    draw = ImageDraw.Draw(slide_hd)
    
    # Fonts
    font_dir = "C:/Windows/Fonts/"
    f_title = ImageFont.truetype(font_dir + "arialbd.ttf", 50)
    f_header = ImageFont.truetype(font_dir + "arialbd.ttf", 26)
    f_sub_header = ImageFont.truetype(font_dir + "arialbd.ttf", 20)
    f_bold_lg = ImageFont.truetype(font_dir + "arialbd.ttf", 18)
    f_bold_md = ImageFont.truetype(font_dir + "arialbd.ttf", 16)
    f_bold_sm = ImageFont.truetype(font_dir + "arialbd.ttf", 14)

    C_BLACK = (15, 23, 42)
    C_BLUE_DARK = (30, 58, 138)
    C_GREEN_DARK = (6, 95, 70)
    C_GRAY_DARK = (51, 65, 85)

    # 1. Replace Top Center Title "COALWORKS"
    draw.rectangle([950, 20, 1450, 100], fill=(255, 255, 255))
    draw.text((780, 25), "AI DISASTER COMMAND CENTER", font=f_title, fill=C_BLACK)

    # 2. Replace Top Left Oval Badge "Arize" with "HexaHack"
    draw.ellipse([140, 30, 360, 135], fill=(255, 255, 255), outline=C_BLUE_DARK, width=4)
    draw.text((185, 60), "HexaHack", font=f_header, fill=C_BLUE_DARK)

    # 3. Replace Top Right Logo with RMK Innovate Hackathon 2026 Badge
    draw.ellipse([2080, 20, 2350, 140], fill=(236, 253, 245), outline=C_GREEN_DARK, width=4)
    draw.text((2100, 50), "RMK INNOVATE", font=f_bold_lg, fill=C_GREEN_DARK)
    draw.text((2145, 85), "2026", font=f_header, fill=C_GREEN_DARK)

    # 4. Replace Main Solution Sentence
    draw.rectangle([110, 180, 1320, 270], fill=(255, 255, 255))
    draw.text((110, 185), "AI Disaster Command Center is an emergency response platform that combines App, Web,", font=f_sub_header, fill=C_BLACK)
    draw.text((110, 220), "and IoT for a faster, safer, and more efficient disaster management process.", font=f_sub_header, fill=C_BLACK)

    # 5. Replace 6 Bullet Texts (Keeping original bullet points & icons)
    # Column 1 (Left Bullets)
    draw.rectangle([170, 290, 750, 380], fill=(255, 255, 255))
    draw.text((170, 292), "Web dashboard for supervisors to monitor activities,", font=f_bold_md, fill=C_BLACK)
    draw.text((170, 318), "plan routes, track tasks, and handover dispatches", font=f_bold_md, fill=C_GRAY_DARK)

    draw.rectangle([170, 400, 750, 490], fill=(255, 255, 255))
    draw.text((170, 402), "AI-powered assistant suggests disaster routing", font=f_bold_md, fill=C_BLACK)
    draw.text((170, 428), "and assigns the right personnel to handle dispatches", font=f_bold_md, fill=C_GRAY_DARK)

    draw.rectangle([170, 510, 750, 600], fill=(255, 255, 255))
    draw.text((170, 512), "OCR is used to scan and convert paper logbooks", font=f_bold_md, fill=C_BLACK)
    draw.text((170, 538), "into easy template-based digital forms", font=f_bold_md, fill=C_GRAY_DARK)

    # Column 2 (Right Bullets)
    draw.rectangle([780, 290, 1350, 380], fill=(255, 255, 255))
    draw.text((780, 292), "Mobile app for field responders to view shift details", font=f_bold_md, fill=C_BLACK)
    draw.text((780, 318), "and log events like hazards, alerts, injuries, etc.", font=f_bold_md, fill=C_GRAY_DARK)

    draw.rectangle([780, 400, 1350, 490], fill=(255, 255, 255))
    draw.text((780, 402), "Admin Dashboard for easy integration with existing", font=f_bold_md, fill=C_BLACK)
    draw.text((780, 428), "NDMA/SDMA-compliant emergency operation plans", font=f_bold_md, fill=C_GRAY_DARK)

    draw.rectangle([780, 510, 1350, 600], fill=(255, 255, 255))
    draw.text((780, 512), "Easy data migration from existing municipal systems", font=f_bold_md, fill=C_BLACK)
    draw.text((780, 538), "using data mapping and APIs", font=f_bold_md, fill=C_GRAY_DARK)

    # 6. Replace Impact Callout Paragraph
    draw.rectangle([110, 625, 1350, 735], fill=(255, 255, 255))
    draw.text((110, 630), "We solve the problem with complete disaster emergency software tailored for India,", font=f_bold_lg, fill=C_BLACK)
    draw.text((110, 660), "offering digital dispatches, safety management, and AI/IoT for emergency efficiency.", font=f_bold_lg, fill=C_BLACK)
    draw.text((110, 695), "AI Disaster Command Center is ", font=f_bold_lg, fill=C_BLACK)
    draw.text((410, 695), "50% completed", font=f_bold_lg, fill=C_BLUE_DARK)
    draw.text((580, 695), "; testing and validation are ongoing.", font=f_bold_lg, fill=C_BLACK)

    # 7. Replace Text inside Blue Callout Box next to WHY WE STAND OUT ?
    draw.rectangle([680, 770, 1260, 830], fill=(239, 246, 255))
    draw.text((690, 780), "Our AI/IoT solution digitalizes the EOP, making it dynamic", font=f_bold_sm, fill=C_BLUE_DARK)
    draw.text((690, 802), "for better tracking, efficiency, and real-time updates.", font=f_bold_sm, fill=C_BLUE_DARK)

    # 8. Replace Text below 4 Colored 3D Icons at Bottom (PRESERVING THE ORIGINAL 3D ICONS!)
    # Col 1: Predictive Simulation
    draw.rectangle([270, 850, 650, 1020], fill=(255, 255, 255))
    draw.text((270, 855), "Predictive Simulation & Analysis AI", font=f_bold_md, fill=C_BLACK)
    draw.text((270, 885), "Supervisors can simulate disaster dispatches,", font=f_bold_sm, fill=C_GRAY_DARK)
    draw.text((270, 908), "estimate resource needs for better decisions.", font=f_bold_sm, fill=C_GRAY_DARK)

    # Col 2: Optimizing Workflows
    draw.rectangle([730, 850, 1120, 1020], fill=(255, 255, 255))
    draw.text((730, 855), "Optimizing Workflows & Resources", font=f_bold_md, fill=C_BLACK)
    draw.text((730, 885), "Our AI predicts hazards, plans dispatches,", font=f_bold_sm, fill=C_GRAY_DARK)
    draw.text((730, 908), "assigns tasks, optimizes emergency resources.", font=f_bold_sm, fill=C_GRAY_DARK)

    # Col 3: Cross-Platform Solution
    draw.rectangle([1240, 850, 1630, 1020], fill=(255, 255, 255))
    draw.text((1240, 855), "Cross-Platform Solution with Docker", font=f_bold_md, fill=C_BLACK)
    draw.text((1240, 885), "Our Product ensures consistent performance", font=f_bold_sm, fill=C_GRAY_DARK)
    draw.text((1240, 908), "and accessibility across environments.", font=f_bold_sm, fill=C_GRAY_DARK)

    # Col 4: Scalable IoT Deployment
    draw.rectangle([1750, 850, 2350, 1020], fill=(255, 255, 255))
    draw.text((1750, 855), "Scalable IoT Deployment for Safety", font=f_bold_md, fill=C_BLACK)
    draw.text((1750, 885), "Our IoT devices ensure responder safety", font=f_bold_sm, fill=C_GRAY_DARK)
    draw.text((1750, 908), "and emergency efficiency, even if no internet.", font=f_bold_sm, fill=C_GRAY_DARK)

    # 9. Replace Prototype Labels on Right Side
    draw.rectangle([1400, 190, 1850, 220], fill=(255, 255, 255))
    draw.text((1400, 195), "Designed for field responders & rescue teams", font=f_bold_sm, fill=C_GRAY_DARK)

    draw.rectangle([1980, 180, 2220, 210], fill=(255, 255, 255))
    draw.text((1980, 185), "Spread across disaster zones", font=f_bold_sm, fill=C_GRAY_DARK)

    draw.rectangle([1400, 580, 1620, 610], fill=(255, 255, 255))
    draw.text((1400, 585), "IoT device for field responders", font=f_bold_sm, fill=C_GRAY_DARK)

    draw.rectangle([1920, 610, 2250, 660], fill=(255, 255, 255))
    draw.text((1920, 615), "Designed for Command Supervisors", font=f_bold_md, fill=C_BLACK)
    draw.text((1920, 638), "and EOC Admin", font=f_bold_sm, fill=C_GRAY_DARK)

    # Save final photo-based edited high resolution slide
    output_path = r"C:\Users\hp\.gemini\antigravity-ide\brain\c8a29d54-247d-4ba7-a392-d2cc74303edc\sih_presentation_slide_2_1789451011408.jpg"
    slide_hd.convert('RGB').save(output_path, quality=95)
    print(f"Exact photo-based Slide 2 generated successfully at {output_path}")

if __name__ == "__main__":
    build_photo_based_slide_2()
