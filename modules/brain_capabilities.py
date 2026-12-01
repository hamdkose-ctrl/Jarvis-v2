"""Shared capability, operation and fail-closed code vocabulary for Brain.

This module owns names and literals only. It contains no text parsing, routing,
model call, decision or execution authority; those stay in brain_understanding
and the Core. brain_understanding re-exports these names for existing callers.
"""

# Advisory modes are a closed vocabulary; their natural-language detection
# remains in brain_understanding.
ADVISORY_DECISION = "decision"
ADVISORY_CRITIQUE = "critique"
ADVISORY_GUIDANCE = "guidance"
ADVISORY_ARGUMENT_KEY = "advisory"
ADVISORY_MODES = frozenset({ADVISORY_DECISION, ADVISORY_CRITIQUE, ADVISORY_GUIDANCE})

# Request classification codes.
ACTION_REQUEST_CODE = "ENDS_WITH_ACTION"
EXECUTION_REQUEST_CODE = "EXECUTION_REQUEST"
EXPLANATION_REQUEST_CODE = "EXPLANATION_REQUEST"

# Notes.
NOTES_WRITE_CAPABILITY = "notes.write"
NOTE_TARGET_UNRESOLVED = "note target unresolved"
NOTE_TARGET_AMBIGUOUS = "note target ambiguous"
NOTE_UPDATE_TEXT_MISSING = "note update text missing"
NOTE_SEARCH_QUERY_MISSING = "note search query missing"

# Files and folders.
FILE_SUMMARIZE = "summarize"
FILE_ANALYZE = "analyze"
FILE_OPEN = "open"
FILE_LOCATE = "locate"
FILE_LIST = "list"
FILE_COMPARE = "compare"
FILE_TRANSLATE = "translate"
FILE_CONVERT = "convert"
FILE_TARGET_UNRESOLVED = "file target unresolved"
FILE_TRANSLATION_TARGET_MISSING = "file translation target missing"
FILE_CONVERSION_FORMAT_MISSING = "file conversion format missing"
FILE_MUTATE_CAPABILITY = "files.mutate"
ORGANIZE_CAPABILITY = "files.organize"
ORGANIZE_OPERATION = "organize"
ORGANIZE_TARGET_AMBIGUOUS = "organize target ambiguous"
FOLDER_ANALYSIS_CAPABILITY = "files.folder_analyze"
FOLDER_ANALYSIS_OPERATION = "analyze"

# Desktop, visual and media surfaces.
SCREEN_CAPABILITY = "screen.analyze"
WINDOW_LIST_CAPABILITY = "desktop.windows.list"
WINDOW_OP_CAPABILITY = "desktop.window.op"
APP_OPEN_CAPABILITY = "app.open"
APP_CLOSE_CAPABILITY = "app.close"
APP_TARGET_MISSING = "APP_TARGET_MISSING"
VISUAL_CAPABILITY = "visual.create"
AUDIO_CAPABILITY = "pc.audio.action"
MEDIA_CAPABILITY = "pc.media.action"
SCREEN_CAPTURE_CAPABILITY = "screen.capture"

# System controls and levels.
SHUTDOWN_REQUEST_CAPABILITY = "pc.shutdown.request"
SHUTDOWN_CANCEL_CAPABILITY = "pc.shutdown.cancel"
WAKE_ENABLE_CAPABILITY = "voice.wake.enable"
WEATHER_CITY_SET_CAPABILITY = "weather.city.set"
WEATHER_CITY_RESET_CAPABILITY = "weather.city.reset"
LEVEL_CAPABILITY = "pc.level.set"
LEVEL_UNSPECIFIED = "level target unspecified"
WATCHER_CAPABILITY = "watcher.manage"
WATCHER_ACTION_UNSUPPORTED = "watcher action unsupported"

# Communication, finance and photos.
MESSAGE_SEND_CAPABILITY = "message.send"
MESSAGE_READ_CAPABILITY = "message.read"
CONTACTS_MANAGE_CAPABILITY = "contacts.manage"
FINANCE_READ_CAPABILITY = "finance.read"
PHOTO_FOLLOWUP_CODE = "SEMANTIC_PHOTO_FOLLOWUP"
PHOTO_CAPABILITY = "photo.action"
PHOTO_TARGET_AMBIGUOUS = "photo target ambiguous"
PHOTO_TARGET_UNRESOLVED = "photo target unresolved"
TRANSLATE_SOURCE_MISSING = "translate source missing"
RESEARCH_MAX_QUERY = 1000
