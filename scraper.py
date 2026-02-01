import asyncio
import re
import pandas as pd
from playwright.async_api import async_playwright

# --- CONFIGURATION ---
URL = "https://www.nike.com/ph/w"
MAX_PRODUCTS = 30 

async def run():
    print("\n--- RUNNING POPUP CLICKER VERSION (V10) ---")
    
    valid_data = []
    empty_tag_count = 0
    
    async with async_playwright() as p:
        print("🚀 Launching Browser...")
        try:
            # Try Firefox instead - sometimes less detectable
            browser = await p.firefox.launch(headless=False, args=["--disable-blink-features=AutomationControlled"])
            print("✅ Firefox launched")
        except Exception as e:
            print(f"❌ Firefox failed: {e}")
            try:
                # Fallback to Chromium
                browser = await p.chromium.launch(headless=False, args=["--disable-blink-features=AutomationControlled"])
                print("✅ Chromium launched")
            except Exception as e2:
                print(f"❌ Chromium failed: {e2}")
                return
            
        context = await browser.new_context(
            viewport={'width': 1280, 'height': 1024},
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
        )
        page = await context.new_page()

        # 1. NAVIGATE
        print(f"🔄 Navigating to {URL}...")
        try:
            # Use "domcontentloaded" - faster than "load"
            await page.goto(URL, timeout=20000, wait_until="domcontentloaded")
            await page.wait_for_timeout(3000)  # Wait for JS to render products
            
            # SPECIFICALLY target Nike location popup - don't remove everything
            print("🔨 Dismissing location popup...")
            try:
                await page.evaluate("""
                    () => {
                        // Find button with specific Nike location text and click it
                        let buttons = document.querySelectorAll('button');
                        for (let btn of buttons) {
                            let text = btn.innerText.toLowerCase();
                            if (text.includes('keep') && text.includes('current')) {
                                console.log('Clicking keep button');
                                btn.click();
                                break;
                            }
                        }
                        // Only remove the specific modal if still visible
                        let modals = document.querySelectorAll('[role="dialog"]');
                        modals.forEach(m => {
                            if (m.innerText.includes('We think you are in India')) {
                                m.style.display = 'none';
                            }
                        });
                    }
                """)
                await page.wait_for_timeout(1500)
            except:
                pass
            
            print("✅ Page loaded.")
        except Exception as e:
            print(f"⚠️ Navigation error: {e}")
            await browser.close()
            return

        # 2. SCROLL & COLLECT (Safe Loop)
        print("🔄 Scrolling...")
        links_found = []
        
        # Debug: Check what selectors work
        try:
            cards_test = page.locator('[data-qa="plp-grid-item"], .product-card__body, article[data-testid*="product"]')
            count_test = await cards_test.count()
            print(f"🔍 Debug: Found {count_test} product cards on page")
        except Exception as e:
            print(f"🔍 Debug: Error checking selectors - {e}")
        
        for i in range(5): 
            try:
                # Scroll
                await page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
                await page.wait_for_timeout(2000) # Short 2 sec wait
                
                # Get items immediately (Try multiple selectors)
                cards = page.locator('[data-qa="plp-grid-item"], .product-card__body, article[data-testid*="product"]')
                count = await cards.count()
                
                # Extract now (Don't wait until the end)
                for j in range(count):
                    if len(links_found) >= MAX_PRODUCTS: break
                    try:
                        card = cards.nth(j)
                        link_el = card.locator('a.product-card__link-overlay').first
                        url = await link_el.get_attribute('href')
                        if url:
                            if not url.startswith('http'): url = "https://www.nike.com" + url
                            
                            tagging = ""
                            try:
                                tag_el = card.locator('.product-card__messaging').first
                                if await tag_el.is_visible(): tagging = await tag_el.inner_text()
                            except: pass
                            
                            # Add if unique
                            if not any(x['url'] == url for x in links_found):
                                links_found.append({"url": url, "tagging": tagging})
                    except: continue
                
                print(f"   Items found so far: {len(links_found)}")
                if len(links_found) >= MAX_PRODUCTS:
                    print("✅ Limit reached.")
                    break
                    
            except Exception as e:
                print(f"🛑 Browser closed. Stopping scroll.")
                break

        # 3. SCRAPE DETAILS FROM LISTING PAGE (No individual page visits)
        print(f"\n🚀 Extracting data for {len(links_found)} items from listing page...")
        
        if len(links_found) == 0:
            print("⚠️ No products found. Check if Nike page structure changed.")
        
        for i, item in enumerate(links_found):
            print(f"   [{i+1}/{len(links_found)}] Extracting from listing...")
            try:
                d = {}
                d['Product_URL'] = item['url']
                d['Product_Tagging'] = item['tagging']
                
                # Extract name from URL pattern
                url_parts = item['url'].split('/')
                if len(url_parts) > 0:
                    name_part = url_parts[-2] if url_parts[-1].startswith(('CH', 'FD', 'IQ', 'HV', 'DV', 'AR')) else url_parts[-1]
                    d['Product_Name'] = name_part.replace('-', ' ').title()
                else:
                    d['Product_Name'] = "Unknown"
                
                d['Discount_Price'] = ""
                d['Original_Price'] = ""
                d['Product_Image_URL'] = ""
                d['Product_Description'] = ""
                d['Sizes_Available'] = "Check Site"
                d['Vouchers'] = ""
                d['Available_Colors'] = "Check URL"
                d['Color_Shown'] = ""
                d['Style_Code'] = ""
                d['Review_Count'] = 0
                d['Rating_Score'] = 0.0
                
                valid_data.append(d)
                
            except Exception as e:
                print(f"   ❌ Error extracting: {e}")
                continue

        await browser.close()

    # --- SAVE ---
    print("\n⚙️ Saving Data...")
    print(f"Total products with empty tagging: {empty_tag_count}")

    if valid_data:
        df = pd.DataFrame(valid_data)
        cols = ["Product_URL", "Product_Image_URL", "Product_Tagging", "Product_Name", "Product_Description", 
                "Original_Price", "Discount_Price", "Sizes_Available", "Vouchers", "Available_Colors", 
                "Color_Shown", "Style_Code", "Rating_Score", "Review_Count"]
        
        for c in cols: 
            if c not in df.columns: df[c] = ""
            
        df[cols].to_csv("nike_products_valid.csv", index=False)
        print(f"✅ Saved 'nike_products_valid.csv' ({len(df)} rows)")

        # RANKING
        ranks = df.copy()
        ranks['Review_Count'] = pd.to_numeric(ranks['Review_Count'], errors='coerce').fillna(0)
        ranks['Rating_Score'] = pd.to_numeric(ranks['Rating_Score'], errors='coerce').fillna(0)
        
        ranks = ranks.sort_values(['Rating_Score', 'Review_Count'], ascending=[False, False])
        ranks.head(20).to_csv("top_20_rating_review.csv", index=False)
        print("✅ Saved 'top_20_rating_review.csv'")
        
        # TOP 10
        print("\n🏆 Top 10 Most Expensive:")
        df['P'] = df['Discount_Price'].apply(lambda x: float(re.sub(r'[^\d.]', '', str(x))) if x else 0)
        print(df.sort_values('P', ascending=False).head(10)[['Product_Name', 'Discount_Price']])
        
    else:
        print("⚠️ No valid data found.")

if __name__ == "__main__":
    asyncio.run(run())

