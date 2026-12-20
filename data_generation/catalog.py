# -*- coding: utf-8 -*-
"""Single source of truth for the vehicle catalogue and showroom structure.

The make/model list reflects the brands that actually move volume in the Saudi
market; the price bands are expressed as a (low, high) range in SAR for a
mid-age used unit and are scaled by model year in the generator.
"""

# make -> (arabic, country, [ (model, arabic, segment, base_low, base_high) ])
CATALOG = {
    "Toyota": ("تويوتا", "Japan", [
        ("Camry",        "كامري",      "sedan",     55000, 115000),
        ("Corolla",      "كورولا",     "sedan",     45000,  92000),
        ("Yaris",        "يارس",       "sedan",     35000,  68000),
        ("Land Cruiser", "لاند كروزر", "suv",      180000, 420000),
        ("Prado",        "برادو",      "suv",      120000, 265000),
        ("Fortuner",     "فورتشنر",    "suv",       95000, 180000),
        ("RAV4",         "راف فور",    "suv",       80000, 150000),
        ("Hilux",        "هايلكس",     "pickup",    70000, 150000),
        ("Innova",       "اينوفا",     "van",       60000, 110000),
    ]),
    "Hyundai": ("هيونداي", "South Korea", [
        ("Elantra",   "النترا",    "sedan",     45000,  92000),
        ("Accent",    "اكسنت",     "sedan",     32000,  62000),
        ("Sonata",    "سوناتا",    "sedan",     55000, 105000),
        ("Tucson",    "توسان",     "suv",       65000, 128000),
        ("Santa Fe",  "سنتافي",    "suv",       80000, 160000),
        ("Creta",     "كريتا",     "suv",       50000,  95000),
        ("H1",        "اتش 1",     "van",       55000, 105000),
    ]),
    "Nissan": ("نيسان", "Japan", [
        ("Sunny",    "صني",      "sedan",     30000,  58000),
        ("Altima",   "التيما",   "sedan",     50000,  98000),
        ("Patrol",   "باترول",   "suv",      150000, 390000),
        ("X-Trail",  "اكس تريل", "suv",       60000, 120000),
        ("Navara",   "نافارا",   "pickup",    58000, 115000),
        ("Urvan",    "اورفان",   "van",       55000, 105000),
    ]),
    "Kia": ("كيا", "South Korea", [
        ("Cerato",   "سيراتو",  "sedan",     42000,  85000),
        ("Rio",      "ريو",     "hatchback", 32000,  62000),
        ("Pegas",    "بيجاس",   "sedan",     28000,  52000),
        ("Sportage", "سبورتاج", "suv",       62000, 125000),
        ("Sorento",  "سورينتو", "suv",       78000, 155000),
        ("Carnival", "كرنفال",  "van",       85000, 165000),
    ]),
    "Chevrolet": ("شيفروليه", "USA", [
        ("Malibu",    "ماليبو",   "sedan",   42000,  88000),
        ("Captiva",   "كابتيفا",  "suv",     48000,  92000),
        ("Tahoe",     "تاهو",     "suv",    120000, 265000),
        ("Silverado", "سلفرادو",  "pickup", 110000, 230000),
        ("Groove",    "جروف",     "suv",     38000,  70000),
    ]),
    "Ford": ("فورد", "USA", [
        ("Taurus",    "تورس",    "sedan",   45000,  92000),
        ("Explorer",  "اكسبلورر","suv",     85000, 180000),
        ("F-150",     "اف 150",  "pickup", 115000, 245000),
        ("Territory", "تيريتوري","suv",     55000, 100000),
    ]),
    "GMC": ("جي ام سي", "USA", [
        ("Yukon",   "يوكن",   "suv",    135000, 300000),
        ("Sierra",  "سييرا",  "pickup", 120000, 255000),
        ("Terrain", "تيرين",  "suv",     65000, 125000),
    ]),
    "Lexus": ("لكزس", "Japan", [
        ("ES",  "اي اس",  "sedan", 95000, 210000),
        ("LX",  "ال اكس", "suv",  260000, 580000),
        ("RX",  "ار اكس", "suv",  120000, 265000),
        ("NX",  "ان اكس", "suv",   95000, 190000),
    ]),
    "Honda": ("هوندا", "Japan", [
        ("Accord", "اكورد", "sedan", 55000, 110000),
        ("Civic",  "سيفيك", "sedan", 45000,  95000),
        ("CR-V",   "سي ار في", "suv", 65000, 130000),
        ("Pilot",  "بايلوت", "suv",   85000, 165000),
    ]),
    "Mazda": ("مازدا", "Japan", [
        ("Mazda 3", "مازدا 3", "sedan", 45000,  92000),
        ("Mazda 6", "مازدا 6", "sedan", 55000, 108000),
        ("CX-5",    "سي اكس 5", "suv",  62000, 125000),
        ("CX-9",    "سي اكس 9", "suv",  85000, 165000),
    ]),
    "Mitsubishi": ("ميتسوبيشي", "Japan", [
        ("Lancer",   "لانسر",   "sedan",  32000,  62000),
        ("Attrage",  "اتراج",   "sedan",  28000,  52000),
        ("Pajero",   "باجيرو",  "suv",    70000, 145000),
        ("L200",     "ال 200",  "pickup", 55000, 108000),
        ("Xpander",  "اكسباندر","van",    48000,  88000),
    ]),
    "MG": ("ام جي", "China", [
        ("MG5",  "ام جي 5",  "sedan", 32000, 62000),
        ("MG ZS","ام جي زد اس", "suv", 38000, 72000),
        ("MG HS","ام جي اتش اس", "suv", 48000, 92000),
        ("RX5",  "ار اكس 5", "suv",   42000, 80000),
    ]),
    "Changan": ("شانجان", "China", [
        ("Eado",   "ايادو",  "sedan", 30000, 58000),
        ("Alsvin", "الصفين", "sedan", 26000, 48000),
        ("CS35",   "سي اس 35","suv",  34000, 65000),
        ("CS75",   "سي اس 75","suv",  42000, 82000),
    ]),
    "Geely": ("جيلي", "China", [
        ("Emgrand",  "امجراند", "sedan", 30000, 58000),
        ("Coolray",  "كولراي",  "suv",   38000, 72000),
        ("Okavango", "اوكافانجو","suv",  48000, 90000),
    ]),
    "Isuzu": ("ايسوزو", "Japan", [
        ("D-Max", "دي ماكس", "pickup", 55000, 108000),
        ("MU-X",  "ام يو اكس","suv",   68000, 130000),
    ]),
}

BRANCHES = [
    ("Sultanah Main Showroom", "معرض السلطانة الرئيسي", "MED-01", "Al Madinah"),
    ("Quba Branch",            "فرع قباء",              "MED-02", "Al Madinah"),
    ("King Abdullah Rd Branch","فرع طريق الملك عبدالله","MED-03", "Al Madinah"),
]

COLORS = ["White", "Silver", "Black", "Grey", "Blue", "Beige", "Red", "Brown"]
COLORS_WEIGHTS = [34, 18, 16, 11, 7, 6, 5, 3]
