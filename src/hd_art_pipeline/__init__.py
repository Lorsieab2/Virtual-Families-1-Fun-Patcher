"""The offline HD art pipeline (developer tool, never shipped): waifu2x swin_unet 2x and 4x art for a game's
pictures, made once, cached, listed with hashes.  hd_art_build.py is game-agnostic; each game adds a small config
(vv1_config.py) that says which pictures the game loads and how its sheets are cut into cells."""
