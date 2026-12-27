.PHONY: sync

PUBLIC_DIR := public

# One-way static export for Cloudflare. Overwrites files in public/
# without touching or deleting backend files.

re: clean sync
clean:
	@rm -rf $(PUBLIC_DIR)
	@echo "$(PUBLIC_DIR) removed."
sync:
	@mkdir -p $(PUBLIC_DIR)/assets
	@cp -f index.html $(PUBLIC_DIR)/index.html
	@cp -f robots.txt $(PUBLIC_DIR)/robots.txt
	@cp -f sitemap.xml $(PUBLIC_DIR)/sitemap.xml
	@cp -f _headers $(PUBLIC_DIR)/_headers
	@cp -R assets/. $(PUBLIC_DIR)/assets/
	@rm -rf $(PUBLIC_DIR)/theme
	@echo "Synced index.html, robots.txt, sitemap.xml, _headers, and assets/ into $(PUBLIC_DIR)/"
