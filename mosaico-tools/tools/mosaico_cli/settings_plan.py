"""Read-only settings navigation advice for the editable design brief."""

from pathlib import Path

from .locale_plan import load_plan, tag
from .project import resolve_project


# Alternate affordances open the same surface. They are never extra menus.
ROUTES = {
    "utility": ("top-right-gear", "swipe-down"),
    "clock": ("swipe-down", "tap-to-reveal-gear"),
    "fullscreen": ("swipe-down", "long-press-empty-area"),
    "game": ("pause-menu", "main-menu"),
    "camera": ("toolbar-gear", "swipe-down"),
    "minimal": ("compact-button", "swipe-down"),
}


def add_settings_plan(commands):
    parser = commands.add_parser("settings-plan", help="Suggest settings navigation without editing the app")
    parser.set_defaults(command="project-settings-plan")
    parser.add_argument("--app-type", required=True, choices=tuple(ROUTES))
    parser.add_argument("--project", help="Read an existing application's language plan")
    languages = parser.add_mutually_exclusive_group()
    languages.add_argument("--locale", action="append", help="Planned UI language (repeat for each)")
    languages.add_argument("--text-free", action="store_true", help="No localizable UI")
    parser.add_argument("--existing-entry", action="store_true", help="Keep the established navigation")
    parser.add_argument("--has-settings", action="store_true", help="User preferences beyond language")
    parser.add_argument("--phone-setup", action="store_true", help="User needs phone enrollment")
    parser.add_argument("--gesture-conflict", action="store_true", help="Avoid shortcuts that consume app gestures")


def settings_plan(args, context):
    locales = None
    if args.text_free:
        locales = []
    elif args.locale:
        locales = list(dict.fromkeys(tag(value) for value in args.locale))
    elif args.project:
        root = resolve_project(context.workspace, args.project, Path.cwd()).resolve()
        plan = load_plan(root)
        if plan:
            locales = plan["app_locales"]
    elif not args.existing_entry:
        locales = ["zh-CN", "en"]

    review = []
    if locales is None:
        review.append("Check the existing UI languages before proposing a new selector.")
    multilingual = locales is not None and len(locales) > 1
    needed = args.has_settings or args.phone_setup or multilingual
    alternate = None
    language = "settings/app-language" if multilingual else None
    if args.existing_entry:
        entry, surface, language = "preserve", "existing", "preserve"
        review.append("Reuse the working entry and controls. Do not add a second route or relocate them.")
        if multilingual:
            review.append("If a picker is missing, put Language inside the existing settings surface.")
    elif needed:
        entry, alternate = ROUTES[args.app_type]
        if args.gesture_conflict:
            if entry == "swipe-down":
                entry, alternate = "visible-gear", None
            elif alternate == "swipe-down":
                alternate = None
        if entry == "swipe-down":
            review.append("Show a first-use hint and a reachable fallback if the gesture is unavailable.")
        if not args.has_settings and not args.phone_setup:
            surface = "language-sheet"
        else:
            surface = "compact-sheet" if args.app_type == "minimal" else "settings"
    elif locales is None:
        entry, surface = "inspect", None
    else:
        entry, surface = "none", None

    return {
        "command": "project settings-plan",
        "app_type": args.app_type,
        "app_locales": locales,
        "entry": entry,
        "alternative": alternate,
        "surface": surface,
        "language": language,
        "phone_setup": "settings/scan-to-configure" if args.phone_setup else None,
        "review": review,
        "checks": [
            "Confirm the entry and Back path in the design brief.",
            "Keep the full touch target inside the R60 safe area and avoid gesture conflicts.",
            "Verify Back restores the previous screen and session state in each UI language.",
        ] if entry not in ("none", "inspect") else [],
    }
