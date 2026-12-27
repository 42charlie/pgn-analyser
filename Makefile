.PHONY: sync

PUBLIC_DIR := public

# One-way static export for Cloudflare Pages. Overwrites files in public/
# without touching or deleting backend files.
sync:
	@mkdir -p $(PUBLIC_DIR)/assets $(PUBLIC_DIR)/theme
	@cp -f index.html $(PUBLIC_DIR)/index.html
	@cp -R assets/. $(PUBLIC_DIR)/assets/
	@cp -R chess.com/theme/. $(PUBLIC_DIR)/theme/
	@echo "Synced index.html, assets/, and theme/ into $(PUBLIC_DIR)/"
