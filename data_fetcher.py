import requests
import pandas as pd
from bs4 import BeautifulSoup
from datetime import datetime, timedelta
import io
import time
import random

class TDCCScraper:
    def __init__(self):
        self.base_url = "https://www.tdcc.com.tw/portal/zh/smWeb/qryStock"
        self.opendata_url = "https://opendata.tdcc.com.tw/getOD.ashx?id=1-5"
        self.session = requests.Session()
        # Use headers that Worked in debug_deep.py
        self.headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8,application/signed-exchange;v=b3;q=0.7',
            'Accept-Language': 'zh-TW,zh;q=0.9,en-US;q=0.8,en;q=0.7',
            'Cache-Control': 'max-age=0',
            'Connection': 'keep-alive',
            'Upgrade-Insecure-Requests': '1',
            "Referer": "https://www.tdcc.com.tw/portal/zh/smWeb/qryStock",
            "Origin": "https://www.tdcc.com.tw"
        }
        self.session.headers.update(self.headers)
        requests.packages.urllib3.disable_warnings()

    def fetch_latest_opendata(self):
        """Fetch the latest available data from Open Data (reliable)."""
        print(f"Fetching latest Open Data...")
        try:
            r = requests.get(self.opendata_url, headers=self.headers, verify=False, timeout=10)
            if r.status_code == 200:
                df = pd.read_csv(io.StringIO(r.content.decode('utf-8', errors='ignore')))
                df.columns = [c.strip() for c in df.columns]
                # Clean Stock ID
                if '證券代號' in df.columns:
                    df['證券代號'] = df['證券代號'].astype(str).str.strip()
                if '持股分級' in df.columns:
                    df['持股分級'] = pd.to_numeric(df['持股分級'], errors='coerce').fillna(0).astype(int)
                
                # Standardize Date Format (YYYYMMDD -> YYYY-MM-DD)
                if '資料日期' in df.columns:
                    df['資料日期'] = df['資料日期'].astype(str)
                    # Convert 20260109 -> 2026-01-09
                    df['資料日期'] = pd.to_datetime(df['資料日期'], format='%Y%m%d', errors='coerce').dt.strftime('%Y-%m-%d')
                    
                return df
            else:
                print(f"OpenData failed: {r.status_code}")
                return pd.DataFrame()
        except Exception as e:
            print(f"OpenData Error: {e}")
            return pd.DataFrame()

    def fetch_history_single_date(self, stock_id, date_str):
        """
        Scrape TDCC website for a specific date using gathered tokens.
        """
        print(f"Scraping {stock_id} for {date_str}...")
        
        # Use a FRESH session for each attempt to avoid cookie contamination/blocking
        session = requests.Session()
        session.headers.update(self.headers)
        
        try:
            # 1. GET page to get Tokens
            r_get = session.get(self.base_url, verify=False, timeout=10)
            if r_get.status_code != 200:
                print(f"Failed to load base page: {r_get.status_code}")
                return pd.DataFrame()
                
            soup = BeautifulSoup(r_get.text, 'html.parser')
            form = soup.find('form')
            if not form:
                print("No form found on page.")
                return pd.DataFrame()
            
            # Extract all input values to preserve tokens (SYNCHRONIZER_TOKEN, etc.)
            payload = {}
            for inp in form.find_all('input'):
                name = inp.get('name')
                val = inp.get('value', '')
                if name:
                    payload[name] = val
            
            # Update with our target query
            payload['scaDate'] = date_str
            payload['StockNo'] = stock_id
            payload['stockNo'] = stock_id # Set lowercase too!
            payload['method'] = 'submit' # Ensure method is set
            payload['sqlMethod'] = 'StockNo'
            
            # Ensure strict matching with debug_deep.py which worked:
            
            # 2. POST
            # time.sleep(random.uniform(0.5, 1.5)) # Remove sleep to match debug script
            r_post = session.post(self.base_url, data=payload, verify=False, timeout=10)
            
            if r_post.status_code == 200:
                soup_post = BeautifulSoup(r_post.text, 'html.parser')
                table = soup_post.find('table', class_='table')
                
                if not table:
                    if "查無資料" in r_post.text:
                        print(f"No data for {date_str} (Msg found)")
                    else:
                        print(f"Table not found for {date_str}")
                    return pd.DataFrame()
                
                # Parse Table
                rows = []
                trs = table.find_all('tr')
                for tr in trs:
                    cols = [td.text.strip().replace(',', '') for td in tr.find_all('td')]
                    
                    if len(cols) >= 4:
                       rows.append(cols)

                if not rows:
                    return pd.DataFrame()

                data = []
                for r_data in rows:
                    if len(r_data) == 5:
                         # Index 0 is Sequence (1, 2... 15)
                         if r_data[0].isdigit():
                             data.append(r_data)
                    elif len(r_data) == 4:
                         # Maybe missing seq?
                         if r_data[0].isdigit():
                             data.append(r_data)
                
                if not data:
                    print("Rows found but filtered out.")
                    return pd.DataFrame()
                
                df = pd.DataFrame(data)
                
                # Select columns: [Sequence (Level), People, Shares, Percent]
                # Original indices: 0, 2, 3, 4
                df = df.iloc[:, [0, 2, 3, 4]]
                
                df.columns = ['持股分級', '人數', '股數', '占集保庫存數比例%']
                
                # Add Metadata
                try:
                    formatted_date = pd.to_datetime(date_str, format='%Y%m%d').strftime('%Y-%m-%d')
                except:
                    formatted_date = date_str
                    
                df['資料日期'] = formatted_date
                df['證券代號'] = stock_id
                
                # Clean Types
                df['持股分級'] = pd.to_numeric(df['持股分級'], errors='coerce')
                df['人數'] = pd.to_numeric(df['人數'], errors='coerce')
                df['股數'] = pd.to_numeric(df['股數'], errors='coerce')
                df['占集保庫存數比例%'] = pd.to_numeric(df['占集保庫存數比例%'], errors='coerce')
                
                return df
                
            else:
                print(f"POST failed: {r_post.status_code}")
                return pd.DataFrame()

        except Exception as e:
            print(f"Error fetching {date_str}: {e}")
            return pd.DataFrame()

    def get_past_fridays(self, weeks=8):
        """Get a list of dates (YYYYMMDD) for past N Fridays."""
        fridays = []
        today = datetime.now()
        # Find last Friday
        delta = (today.weekday() - 4) % 7
        last_friday = today - timedelta(days=delta)
        
        for i in range(weeks):
            d = last_friday - timedelta(weeks=i)
            fridays.append(d.strftime('%Y%m%d'))
            
        return fridays

    def get_trend_data(self, stock_id, weeks=8):
        """
        Main method to get trend data.
        1. Fetch Open Data (Latest)
        2. Fetch History (Scraping)
        3. Combine
        """
        all_dfs = []
        
        # 1. Latest Open Data
        latest_df = self.fetch_latest_opendata()
        if not latest_df.empty:
            # Filter for stock
            stock_df = latest_df[latest_df['證券代號'] == str(stock_id)].copy()
            if not stock_df.empty:
                all_dfs.append(stock_df)
                # Get the date of latest data to avoid re-fetching
                latest_date = str(stock_df['資料日期'].iloc[0])
            else:
                 latest_date = ""
        else:
            latest_date = ""

        # 2. History
        dates = self.get_past_fridays(weeks)
        for d in dates:
            # Open Data date is YYYY-MM-DD, loop date is YYYYMMDD
            # Convert loop date to YYYY-MM-DD for comparison
            d_formatted = f"{d[:4]}-{d[4:6]}-{d[6:]}"
            
            if d_formatted == latest_date: 
                print(f"Skipping {d} (already have latest)")
                continue
                
            # Scrape
            print(f"Trying {d}...")
            df = self.fetch_history_single_date(stock_id, d)
            if not df.empty:
                all_dfs.append(df)
            else:
                print(f"No data for {d}")
        
        # 3. Combine
        if not all_dfs:
            return pd.DataFrame()
            
        final_df = pd.concat(all_dfs, ignore_index=True)
        # Drop duplicates to ensure unique (Date, Level)
        final_df = final_df.drop_duplicates(subset=['資料日期', '持股分級'], keep='last')
        
        # final_df['資料日期'] is now string YYYY-MM-DD
        final_df = final_df.sort_values('資料日期')
        return final_df

    def fetch_stock_name(self, stock_id):
        """
        Fetch the stock name from TDCC website.
        """
        print(f"Fetching Name for {stock_id}...")
        try:
             # Just like fetch_history, but we only need one successful page load
             # We can try the latest Friday or just let the site default?
             # Actually, providing dates is safer. Use get_past_fridays(1)[0]
             dates = self.get_past_fridays(1)
             target_date = dates[0] if dates else '20260109' # Fallback
             
             session = requests.Session()
             session.headers.update(self.headers)
             
             # 1. GET
             r_get = session.get(self.base_url, verify=False, timeout=10)
             soup = BeautifulSoup(r_get.text, 'html.parser')
             form = soup.find('form')
             if not form: return ""
             
             payload = {}
             for inp in form.find_all('input'):
                 name = inp.get('name')
                 val = inp.get('value', '')
                 if name: payload[name] = val
                 
             payload['scaDate'] = target_date
             payload['StockNo'] = stock_id
             payload['stockNo'] = stock_id # Set lowercase too!
             payload['method'] = 'submit'
             payload['sqlMethod'] = 'StockNo'
             
             r_post = session.post(self.base_url, data=payload, verify=False, timeout=10)
             if r_post.status_code == 200:
                 # Regex for "證券名稱：國巨*"
                 import re
                 # Look for pattern: 證券名稱：(Value)
                 match = re.search(r'證券名稱：\s*([^\s<]+)', r_post.text)
                 if match:
                     return match.group(1).strip()
                     
             return ""
        except Exception as e:
            print(f"Error fetching name: {e}")
            return ""

if __name__ == "__main__":
    scraper = TDCCScraper()
    # Test fetch history for last 4 weeks to hit 20251226
    df = scraper.get_trend_data("2327", weeks=4)
    print("Final Result Head:")
    print(df.head())
    print("Unique Dates:", df['資料日期'].unique())
