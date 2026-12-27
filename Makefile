.PHONY: sync

PUBLIC_DIR := public

# One-way static export for Cloudflare Pages. Overwrites files in public/
# without touching or deleting backend files.
sync:
	@mkdir -p $(PUBLIC_DIR)/assets
	@cp -f index.html $(PUBLIC_DIR)/index.html
	@cp -f robots.txt $(PUBLIC_DIR)/robots.txt
	@cp -f sitemap.xml $(PUBLIC_DIR)/sitemap.xml
	@cp -R assets/. $(PUBLIC_DIR)/assets/
	@rm -rf $(PUBLIC_DIR)/theme
	@echo "Synced index.html, robots.txt, sitemap.xml, and assets/ into $(PUBLIC_DIR)/"
