import re

"""DAZ Default Load classification and Browse by Type display definitions.

Raw DAZ values remain in metadata.sqlite3. This module translates the Default Load
content type into a readable main type/subtype for the catalogue UI; it does not
create or curate CMS keywords or user tags.
"""

BROWSE_TAXONOMY = {
    "Characters & Figures": {
        "Characters": (), "Figures": (), "Shapes": (), "Body Morphs": (),
        "Head Morphs": (), "Expressions": (), "Anatomy": (), "Skin": (),
        "Eyes": (), "Makeup": (), "Tattoos": (),
    },
    "Clothing": {
        "Dress": ("Dresses",), "Pants": ("Trousers", "Jeans", "Leggings"),
        "Top": ("Tops",), "Shirt": ("Shirts", "Blouse", "Blouses", "T-Shirt", "T-Shirts"),
        "Skirt": ("Skirts",), "Shorts": (), "Jacket": ("Jackets",), "Coat": ("Coats",),
        "Vest": ("Vests",), "Sweater": ("Sweaters", "Jumper", "Jumpers", "Cardigan", "Cardigans"),
        "Hoodie": ("Hoodies",), "Bodysuit": ("Bodysuits",), "Tunic": ("Tunics",),
        "Underwear": ("Lingerie",), "Bra": ("Bras",), "Panties": ("Briefs",),
        "Swimwear": ("Swimsuit", "Swimsuits", "Bikini", "Bikinis"),
        "Footwear": (), "Boots": (), "Shoes": (), "Sandals": (), "Heels": ("High Heels",),
        "Slippers": (), "Socks": (), "Tights": ("Pantyhose",), "Gloves": (),
        "Headwear": ("Hats", "Caps"), "Armour": ("Armor",), "Belts": ("Belt",),
        "Scarves": ("Scarf",), "Ties": ("Tie",), "Capes & Cloaks": ("Cape", "Cloak", "Cloaks"),
        "Clothing Accessories": ("Clothing Accessory", "Clothing Accessories"),
    },
    "Poses & Expressions": {
        "Body Poses": (), "Hand Poses": (), "Facial Expressions": ("Expressions",),
        "Multi-Figure Poses": (), "Pose Sets": (),
    },
    "Hair": {
        "Hairstyles": ("Hair",), "Hair Materials": (), "Hair Accessories": (),
        "Beards": ("Facial Hair",),
    },
    "Props & Furniture": {
        "Furniture": (), "Decor": ("Decoration",), "Architecture": (),
        "Vehicles": (), "Tools": (), "Weapons": (), "Food": (), "Plants": (),
        "Household Items": (), "Containers": (), "Electrical": (), "Effects": (),
        "Industrial": (), "Kitchenware": (), "Machinery": (), "Medical": (),
        "Musical Instruments": ("Musical",), "Office": (), "Sports": (),
        "Toys": (), "Other Props": ("Props", "Prop"),
    },
    "Environments & Scenes": {
        "Interiors": ("Interior", "Rooms", "Room"), "Exteriors": ("Exterior",),
        "Buildings": ("Building",), "Landscapes": ("Landscape",),
        "Complete Scenes": ("Scene", "Set", "Scenes"), "Environment Assets": ("Environments",),
    },
    "Lighting & HDRI": {
        "Lights": ("Light",), "Light Sets": (), "HDRI Maps": ("HDRI", "Environment Maps"),
        "Lighting Presets": (),
    },
    "Materials & Shaders": {
        "Skin Materials": (), "Eye Materials": (), "Hair Materials": (),
        "Clothing Materials": (), "Shaders": ("Shader Sets", "Shader"),
        "Layered-Image Materials": ("Layered-Image", "LIE"),
        "Fabric": (), "Metal": (), "Wood": (), "Glass": (),
    },
    "Animation": {
        "Animations": ("Animation",), "Motion Assets": ("Motion",),
    },
    "Cameras & Rendering": {
        "Cameras": ("Camera",), "Camera Presets": (), "Render Settings": (),
        "Render Tools": (),
    },
    "Scripts & Utilities": {
        "Scripts": ("Script",), "Utilities": ("Utility",), "Documentation": ("Documents", "Readme"),
        "Helper Tools": ("Tools",),
    },
    "Simulation & Modifiers": {
        "Simulation Settings": ("Simulation",), "Smoothing": ("Smooth",),
        "Modifiers": ("Modifier",), "Visibility": (), "Reset Utilities": ("Reset",),
    },
}

BROWSE_MAIN_TYPE_ALIASES = {
    "Characters & Figures": ("Figures", "Figure", "Characters", "Character", "Shaping", "Anatomy"),
    "Clothing": ("Clothes", "Clothing", "Wardrobe", "Wearables", "Preset/Wearables", "Garments"),
    "Poses & Expressions": ("Poses", "Pose", "Expressions", "Expression"),
    "Hair": ("Hair", "Hair Products"),
    "Props & Furniture": ("Props", "Prop", "Accessories", "Furniture"),
    "Environments & Scenes": ("Environments", "Environment", "Scenes", "Scene", "Set"),
    "Lighting & HDRI": ("Lighting", "Lights", "HDRI"),
    "Materials & Shaders": ("Materials", "Material", "Shaders", "Shader Sets", "Layered-Image"),
    "Animation": ("Animations", "Motion"),
    "Cameras & Rendering": ("Cameras", "Camera", "Rendering", "Render Settings"),
    "Scripts & Utilities": ("Scripts", "Utilities", "Documents", "Documentation"),
    "Simulation & Modifiers": ("Simulation", "Modifiers", "Visibility", "Reset"),
}

BROWSE_SUBTYPE_ALIASES = {
    main_type: {subtype: aliases for subtype, aliases in subtype_map.items() if aliases}
    for main_type, subtype_map in BROWSE_TAXONOMY.items()
}

def classify_default_load_type(content_type):
    """Map a DAZ Default Load content type to a readable catalogue main type and subtype."""
    parts = [part.strip() for part in str(content_type or "").split("/") if part.strip()]
    if not parts:
        return "", ""
    root = parts[0].casefold()
    leaf = parts[-1]

    # Some DAZ CMS Default Load paths explicitly identify HDRI/environment maps
    # below Preset or another container. Recognise the metadata path itself,
    # never the product's display name or filename.
    normalised_parts = {"".join(char for char in part.casefold() if char.isalnum()) for part in parts}
    if normalised_parts & {"hdri", "hdrimaps", "environmentmap", "environmentmaps"}:
        return "HDRI", "HDRI Maps"

    if root == "actor":
        return "Characters", leaf if len(parts) > 2 else ""
    if root == "follower":
        if len(parts) > 1 and parts[1].casefold() == "wardrobe":
            return "Clothing", leaf if len(parts) > 2 else ""
        if len(parts) > 1 and parts[1].casefold() == "hair":
            return "Hair", leaf if len(parts) > 2 else ""
        if len(parts) > 1 and parts[1].casefold() in {"accessory", "attachment"}:
            return "Accessories", leaf if len(parts) > 2 else parts[1]
        return "Accessories", leaf if len(parts) > 1 else ""
    if root == "prop":
        return "Props", leaf if len(parts) > 1 else ""
    if root == "set":
        return "Environments", leaf if len(parts) > 1 else ""
    if root == "scene":
        return "Scenes", leaf if len(parts) > 1 else ""
    if root == "light":
        return "Lights", leaf if len(parts) > 1 else ""
    if root == "preset" and len(parts) > 1:
        section = parts[1].casefold()
        mapping = {
            "camera": ("Cameras", leaf if len(parts) > 2 else "Camera Presets"),
            "light": ("Lights", leaf if len(parts) > 2 else "Light Presets"),
            "render-settings": ("Render Settings", leaf if len(parts) > 2 else ""),
            "pose": ("Poses", leaf if len(parts) > 2 else ""),
            "material": ("Materials", leaf if len(parts) > 2 else ""),
            "shader": ("Materials", "Shaders"),
            "layered-image": ("Materials", "Layered-Image"),
            "morph": ("Characters", "Morphs"),
            "shape": ("Characters", "Shapes"),
            "animation": ("Animations", leaf if len(parts) > 2 else ""),
            "wearables": ("Clothing", "Wearables"),
        }
        return mapping.get(section, ("Presets", leaf if len(parts) > 2 else parts[1]))
    if root in {"pose", "poses"}:
        return "Poses", leaf if len(parts) > 1 else ""
    if root in {"animation", "animations"}:
        return "Animations", leaf if len(parts) > 1 else ""
    if root in {"utility", "utilities", "script", "scripts"}:
        return "Utilities", leaf if len(parts) > 1 else ""
    if root in {"camera", "cameras"}:
        return "Cameras", leaf if len(parts) > 1 else ""
    if root in {"material", "materials", "shader", "shaders", "shader sets"}:
        return "Materials", leaf if len(parts) > 1 else ""
    if root in {"document", "documents"}:
        return "", ""
    return parts[0], leaf if len(parts) > 1 else ""


def primary_default_load_type(content_types):
    """Choose a product's primary type from its DAZ Default Load types.

    A product can have more than one Default Load type. Prefer the type that
    occurs most often rather than giving Clothing (or any other type) a blanket
    priority over the product's actual dominant content. Use a stable tie-break
    only when the CMS data provides no majority.
    """
    counts = {}
    examples = {}
    for content_type in content_types or ():
        main_type, subtype = classify_default_load_type(content_type)
        if not main_type:
            continue
        counts[main_type] = counts.get(main_type, 0) + 1
        examples.setdefault(main_type, []).append((subtype, str(content_type)))
    if not counts:
        return "", ""
    tie_priority = {
        "Characters": 0, "Environments": 1, "Scenes": 2, "Props": 3,
        "Clothing": 4, "Hair": 5, "Accessories": 6, "Poses": 7,
        "Lights": 8, "Cameras": 9, "Animations": 10, "Materials": 11,
        "Render Settings": 12, "Utilities": 13, "Presets": 14,
    }
    main_type = sorted(
        counts,
        key=lambda value: (-counts[value], tie_priority.get(value, 50), value.casefold()),
    )[0]
    subtypes = [subtype for subtype, _ in examples[main_type] if subtype]
    subtype = sorted(subtypes, key=str.casefold)[0] if subtypes else ""
    return main_type, subtype


def cms_category_levels(category_path):
    """Return the DAZ top-level category and its direct child category.

    DAZ's generic 'Default' root is a container, not a useful product type.
    Deeper levels remain stored in metadata.sqlite3 but are not required for
    the Browse by Type selectors.
    """
    parts = [part.strip() for part in str(category_path or "").split("/") if part.strip()]
    if parts and parts[0].casefold() in {"default", "content"}:
        parts = parts[1:]
    if not parts:
        return "", ""
    # Display-map DAZ's generic Wardrobe root to Clothing; preserve raw metadata.
    if parts[0].casefold() == "wardrobe":
        parts[0] = "Clothing"
    return parts[0], parts[1] if len(parts) > 1 else ""
