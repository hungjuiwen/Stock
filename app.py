import streamlit as st
import pandas as pd
import plotly.graph_objects as go
import plotly.express as px
from data_fetcher import TDCCScraper

# Set page config
st.set_page_config(page_title="台股大戶散戶持股比例趨勢分析", layout="wide")

# Title
st.title("📊 台股集保戶股權分散表 - 持股結構趨勢分析")
st.markdown("資料來源：台灣集中保管結算所 (Open Data + Historical Query)")

# Sidebar Input
st.sidebar.header("查詢設定")
stock_id = st.sidebar.text_input("輸入股票代碼", value="2327")
weeks_to_look = st.sidebar.slider("查詢資料筆數 (集保每週更新)", min_value=1, max_value=20, value=10)

# Definition
st.sidebar.info("""
**定義說明：**
- **資料頻率**：集保戶股權分散表為**每週五**公布一次 (非逐日資料)。
- **散戶**：持股 < 10 張 (等級 1-3)
- **大戶**：持股 > 400 張 (等級 12-15)
- **中實戶**：介於兩者之間
""")

# Level Mapping Description
level_map = {
    1: "1-999股",
    2: "1,000-5,000股",
    3: "5,001-10,000股",
    4: "10,001-15,000股",
    5: "15,001-20,000股",
    6: "20,001-30,000股",
    7: "30,001-40,000股",
    8: "40,001-50,000股",
    9: "50,001-100,000股",
    10: "100,001-200,000股",
    11: "200,001-400,000股",
    12: "400,001-600,000股",
    13: "600,001-800,000股",
    14: "800,001-1,000,000股",
    15: "1,000,001股以上",
    16: "差異", 
    17: "合計"
}

# Categories
def get_category(level):
    if level in [1, 2, 3]: # < 10 lots
        return "Small" # 散戶
    elif level in [12, 13, 14, 15]: # > 400 lots
        return "Big" # 大戶
    elif level in [16, 17, 0]:
        return "Total"
    else:
        return "Medium" # 中實戶

@st.cache_data(ttl=3600)
def load_trend_data_v4(sid, weeks):
    scraper = TDCCScraper()
    df = scraper.get_trend_data(sid, weeks=weeks)
    name = scraper.fetch_stock_name(sid)
    return df, name

if st.sidebar.button("查詢") or stock_id:
    # Clean ID
    stock_id = str(stock_id).strip()
    
    with st.spinner(f"正在抓取 {stock_id} 近 {weeks_to_look} 週資料 (需爬取歷史數據，請稍候)..."):
        try:
            df, stock_name = load_trend_data_v4(stock_id, weeks_to_look)
        except Exception as e:
            st.error(f"發生錯誤: {e}")
            df = pd.DataFrame()
            stock_name = ""
        
    if not df.empty:
        # Sort by date
        df = df.sort_values('資料日期')
        
        # Process Categories
        df['Category'] = df['持股分級'].apply(get_category)
        
        # Aggregate
        # Group by Date, Category -> Sum Percent
        trend = df.groupby(['資料日期', 'Category'])['占集保庫存數比例%'].sum().reset_index()
        
        # Pivot for easy plotting
        pivot = trend.pivot(index='資料日期', columns='Category', values='占集保庫存數比例%').reset_index()
        
        # Fill missing
        for col in ['Big', 'Small', 'Medium']:
            if col not in pivot.columns: pivot[col] = 0
            
        pivot = pivot.sort_values('資料日期')
        
        # Show Latest Date Info
        latest_date = pivot['資料日期'].iloc[-1]
        
        # Display Title with Name if available
        display_title = f"{stock_id} {stock_name} 持股趨勢" if stock_name else f"{stock_id} 持股趨勢"
        st.subheader(f"{display_title} (最新資料: {latest_date})")
        
        # Metrics Delta
        if len(pivot) >= 2:
            prev_big = pivot['Big'].iloc[-2]
            curr_big = pivot['Big'].iloc[-1]
            prev_small = pivot['Small'].iloc[-2]
            curr_small = pivot['Small'].iloc[-1]
            
            c1, c2 = st.columns(2)
            c1.metric("大戶持股比例", f"{curr_big:.2f}%", f"{curr_big - prev_big:.2f}%")
            c2.metric("散戶持股比例", f"{curr_small:.2f}%", f"{curr_small - prev_small:.2f}%", delta_color="inverse")
        else:
            c1, c2 = st.columns(2)
            c1.metric("大戶持股比例", f"{pivot['Big'].iloc[-1]:.2f}%")
            c2.metric("散戶持股比例", f"{pivot['Small'].iloc[-1]:.2f}%")

        # Trend Chart
        st.markdown("### 歷史持股比例走勢圖 (堆疊直條圖)")
        fig = go.Figure()
        
        # Order: Small (Bottom) -> Medium -> Big (Top) or vice versa? 
        # Usually Big on bottom or top. Let's put Small on bottom, then Medium, then Big on top.
        # Or Big (Red), Medium (Gray), Small (Green).
        
        fig.add_trace(go.Bar(
            x=pivot['資料日期'].astype(str), 
            y=pivot['Big'], 
            name='大戶 (>400張)', 
            marker_color='red',
            text=pivot['Big'],
            textposition='auto',
            texttemplate='%{text:.1f}%'
        ))
        fig.add_trace(go.Bar(
            x=pivot['資料日期'].astype(str), 
            y=pivot['Medium'], 
            name='中實戶 (10-400張)', 
            marker_color='gold',
            text=pivot['Medium'],
            textposition='auto',
            texttemplate='%{text:.1f}%'
        ))
        fig.add_trace(go.Bar(
            x=pivot['資料日期'].astype(str), 
            y=pivot['Small'], 
            name='散戶 (<10張)', 
            marker_color='green',
            text=pivot['Small'],
            textposition='auto',
            texttemplate='%{text:.1f}%'
        ))
        
        fig.update_layout(
            barmode='stack', 
            xaxis_title="日期", 
            yaxis_title="比例 (%)", 
            hovermode="x unified",
            legend_title="持股分級"
        )
        st.plotly_chart(fig, use_container_width=True)

        # Data Table
        with st.expander("查看原始數據"):
            display_pivot = pivot.copy()
            display_pivot.columns = ['日期', '大戶(%)', '中實戶(%)', '散戶(%)', '合計'] if 'Total' in pivot.columns else ['日期', '大戶(%)', '中實戶(%)', '散戶(%)']
            st.dataframe(display_pivot.sort_values('日期', ascending=False))
            
    else:
        st.warning(f"找不到 {stock_id} 的資料。")

