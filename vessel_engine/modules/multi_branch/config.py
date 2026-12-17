"""multi_branch constants, in one place (Phase 22.1, 2026-12-16).

A branch is one location or school inside a single vessel (DojoDesk calls it a dojo:
Ranai Karate and Ranai Jojutsu live in one `dojodesk` vessel). Members belong to one or
more branches; staff (managers) are assigned the branches they may run. Owners run all.
"""
MODULE_ID = "multi_branch"        # the feature flag / registry key

MAX_NAME_LENGTH = 120
MAX_SLUG_LENGTH = 60
MAX_TEXT_LENGTH = 120             # federation, city
MAX_WATERMARK_LENGTH = 8          # vertical kanji watermark, e.g. 空手道
MAX_LOGO_PATH_LENGTH = 300
SLUG_PATTERN = r"^[a-z0-9]+(?:-[a-z0-9]+)*$"
