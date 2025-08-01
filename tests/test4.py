import sqlite3
import pandas as pd
import numpy as np
import tkinter as tk
from tkinter import ttk, messagebox
from tkinter.font import Font
import plotly.graph_objects as go
from plotly.subplots import make_subplots
from PIL import Image, ImageTk
import io

DB_PATH = r'C:\Users\Administrator\Documents\codal_scrapper\src\db\financial_data.db'

class FinancialAnalyzer:
    def __init__(self, db_path):
        self.db_path = db_path
        self.conn = None
        self.last_year_month = (1403, 12)  # پیش‌فرض
        
        # ایجاد رابط کاربری
        self.root = tk.Tk()
        self.root.title("تحلیلگر مالی پیشرفته")
        self.root.geometry("1000x800")
        
        # فونت‌ها
        try:
            self.font = Font(family="Vazir", size=12)
            self.font_bold = Font(family="Vazir", size=12, weight="bold")
        except:
            self.font = Font(family="DejaVu Sans", size=12)
            self.font_bold = Font(family="DejaVu Sans", size=12, weight="bold")
        
        self.setup_ui()
        self.init_db()
        self.load_symbols()
        
    def setup_ui(self):
        main_frame = ttk.Frame(self.root, padding="10")
        main_frame.pack(fill=tk.BOTH, expand=True)
        
        control_frame = ttk.Frame(main_frame)
        control_frame.pack(fill=tk.X, pady=5)
        
        # انتخاب نماد برای تحلیل تک‌شرکتی
        ttk.Label(control_frame, text="نماد شرکت:", font=self.font).grid(row=0, column=0, sticky=tk.W, padx=5)
        self.symbol_var = tk.StringVar()
        self.symbol_cb = ttk.Combobox(control_frame, textvariable=self.symbol_var, font=self.font, width=15)
        self.symbol_cb.grid(row=0, column=1, sticky=tk.W, padx=5)
        
        analyze_btn = ttk.Button(control_frame, text="تحلیل", command=self.analyze)
        analyze_btn.grid(row=0, column=2, padx=10)
        
        # انتخاب چند نماد برای مقایسه
        ttk.Label(control_frame, text="مقایسه شرکت‌ها:", font=self.font).grid(row=1, column=0, sticky=tk.W, padx=5)
        self.compare_symbols_var = tk.StringVar()
        self.compare_cb = ttk.Combobox(control_frame, textvariable=self.compare_symbols_var, font=self.font, width=15, state='readonly')
        self.compare_cb.grid(row=1, column=1, sticky=tk.W, padx=5)
        self.compare_cb['values'] = []  # در load_symbols پر می‌شود
        
        compare_btn = ttk.Button(control_frame, text="مقایسه", command=self.compare_companies)
        compare_btn.grid(row=1, column=2, padx=10)
        
        # تنظیم وزن‌دهی رتبه‌بندی
        ttk.Label(control_frame, text="وزن رشد درآمد (%):", font=self.font).grid(row=2, column=0, sticky=tk.W, padx=5)
        self.revenue_weight_var = tk.DoubleVar(value=0.6)
        revenue_weight_entry = ttk.Entry(control_frame, textvariable=self.revenue_weight_var, width=10)
        revenue_weight_entry.grid(row=2, column=1, sticky=tk.W, padx=5)
        
        ttk.Label(control_frame, text="وزن حاشیه سود (%):", font=self.font).grid(row=3, column=0, sticky=tk.W, padx=5)
        self.margin_weight_var = tk.DoubleVar(value=0.4)
        margin_weight_entry = ttk.Entry(control_frame, textvariable=self.margin_weight_var, width=10)
        margin_weight_entry.grid(row=3, column=1, sticky=tk.W, padx=5)
        
        exit_btn = ttk.Button(control_frame, text="خروج", command=self.root.quit)
        exit_btn.grid(row=0, column=3, padx=5)
        
        content_frame = ttk.Frame(main_frame)
        content_frame.pack(fill=tk.BOTH, expand=True)
        
        report_frame = ttk.LabelFrame(content_frame, text="گزارش تحلیل", padding="10")
        report_frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=5)
        
        self.report_text = tk.Text(report_frame, wrap=tk.WORD, font=self.font, height=30, width=60)
        self.report_text.pack(fill=tk.BOTH, expand=True)
        
        scrollbar = ttk.Scrollbar(report_frame, orient=tk.VERTICAL, command=self.report_text.yview)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        self.report_text['yscrollcommand'] = scrollbar.set
        
        chart_frame = ttk.LabelFrame(content_frame, text="نمودارها", padding="10")
        chart_frame.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True, padx=5)
        
        self.chart_label = tk.Label(chart_frame)
        self.chart_label.pack(fill=tk.BOTH, expand=True)
        
        style = ttk.Style()
        style.configure('TButton', font=self.font)
        style.configure('TLabel', font=self.font)
        style.configure('TCombobox', font=self.font)
        style.configure('TFrame', background='white')
        
    def init_db(self):
        try:
            self.conn = sqlite3.connect(self.db_path)
            cursor = self.conn.cursor()
            
            cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='reports'")
            if not cursor.fetchone():
                messagebox.showerror("خطا", "جدول reports در دیتابیس وجود ندارد!")
                self.root.destroy()
                return
            
            cursor.execute("SELECT MAX(year), MAX(month) FROM reports WHERE month IS NOT NULL AND month != 0")
            result = cursor.fetchone()
            if result and result[0] and result[1]:
                self.last_year_month = (result[0], result[1])
                
            self.clean_data()
            
        except sqlite3.Error as e:
            messagebox.showerror("خطای دیتابیس", f"خطا در اتصال به دیتابیس:\n{str(e)}")
            self.root.destroy()
            
    def clean_data(self):
        try:
            cursor = self.conn.cursor()
            
            cursor.execute(""" 
                DELETE FROM reports 
                WHERE symbol IN (
                    SELECT symbol 
                    FROM reports 
                    GROUP BY symbol 
                    HAVING SUM(CASE WHEN year IS NOT NULL AND year != 0 AND quarter IS NULL AND month IS NULL THEN 1 ELSE 0 END) = 0
                )
            """)
            
            cursor.execute("DELETE FROM reports WHERE year IS NULL OR year = 0")
            
            self.conn.commit()
            
        except sqlite3.Error as e:
            self.conn.rollback()
            print(f"خطا در پاکسازی داده‌ها: {str(e)}")
            
    def load_symbols(self):
        try:
            cursor = self.conn.cursor()
            cursor.execute("SELECT DISTINCT symbol FROM reports ORDER BY symbol")
            symbols = [row[0] for row in cursor.fetchall()]
            self.symbol_cb['values'] = symbols
            self.compare_cb['values'] = symbols
            
            if not symbols:
                messagebox.showwarning("هشدار", "دیتابیس خالی است!")
                self.root.destroy()
                
        except sqlite3.Error as e:
            messagebox.showerror("خطا", f"خطا در بارگذاری نمادها:\n{str(e)}")
            
    def analyze(self):
        symbol = self.symbol_var.get().strip()
        if not symbol:
            messagebox.showwarning("هشدار", "لطفاً یک نماد انتخاب کنید!")
            return
            
        self.report_text.delete(1.0, tk.END)
        self.report_text.insert(tk.END, "در حال تحلیل... لطفاً صبر کنید.\n")
        self.root.update()
        
        try:
            df = self.fetch_data()
            
            if df.empty:
                messagebox.showwarning("هشدار", "دیتابیس خالی است!")
                return
                
            if symbol not in df['symbol'].unique():
                self.report_text.delete(1.0, tk.END)
                self.report_text.insert(tk.END, f"نماد {symbol} یافت نشد.")
                return
                
            report = self.generate_report(df, symbol)
            
            self.report_text.delete(1.0, tk.END)
            self.report_text.insert(tk.END, report)
            
            self.plot_data(df, symbol)
            
        except Exception as e:
            messagebox.showerror("خطا", f"خطا در تحلیل داده‌ها:\n{str(e)}")
            self.report_text.delete(1.0, tk.END)
            self.report_text.insert(tk.END, f"خطا در تحلیل نماد {symbol}")
            
    def fetch_data(self):
        try:
            query = "SELECT * FROM reports"
            df = pd.read_sql(query, self.conn)
            df.replace([np.inf, -np.inf], np.nan, inplace=True)
            df.fillna(0, inplace=True)
            return df
        except Exception as e:
            print(f"خطا در دریافت داده‌ها: {str(e)}")
            return pd.DataFrame()
            
    def generate_report(self, df, symbol):
        df_symbol = df[df['symbol'] == symbol]
        industry = df_symbol['industry'].iloc[0] if 'industry' in df_symbol.columns else "نامشخص"
        
        report = f"📊 تحلیل نماد {symbol}\n"
        report += f"🔹 صنعت: {industry}\n\n"
        
        report += self.long_term_analysis(df, symbol, industry)
        report += self.short_term_analysis(df, symbol)
        
        return report
        
    def long_term_analysis(self, df, symbol, industry):
        df_yearly = df[(df['symbol'] == symbol) & (df['month'] == 0)].sort_values('year')
        
        if df_yearly.empty:
            return "📈 تحلیل بلندمدت: داده‌های سالانه در دسترس نیست.\n\n"
            
        df_yearly['revenue_growth'] = df_yearly['revenue'].pct_change() * 100
        df_yearly['profit_margin'] = (df_yearly['net_profit'] / df_yearly['revenue'].replace(0, np.nan)) * 100
        df_yearly['revenue_growth'] = df_yearly['revenue_growth'].fillna(0)
        df_yearly['profit_margin'] = df_yearly['profit_margin'].fillna(0)
        
        df_yearly = df_yearly[
            (df_yearly['revenue_growth'].abs() <= 1000) & 
            (df_yearly['profit_margin'].abs() <= 1000)
        ]
        
        if df_yearly.empty:
            return "📈 تحلیل بلندمدت: داده‌های معتبر برای تحلیل وجود ندارد.\n\n"
            
        avg_revenue_growth = df_yearly['revenue_growth'].mean()
        avg_profit_margin = df_yearly['profit_margin'].mean()
        
        cagr_revenue = self.calculate_cagr(df_yearly['revenue'])
        cagr_profit = self.calculate_cagr(df_yearly['net_profit'])
        
        rank_data = self.calculate_industry_rank(df, symbol, industry)
        
        report = "📈 تحلیل بلندمدت (سالانه):\n"
        report += f"* میانگین رشد درآمد: {avg_revenue_growth:.2f}%\n"
        report += f"* حاشیه سود: {avg_profit_margin:.2f}%\n"
        report += f"* نرخ رشد مرکب درآمد: {cagr_revenue:.2f}%\n"
        report += f"* نرخ رشد مرکب سود: {cagr_profit:.2f}%\n"
        report += rank_data['rank_str'] + "\n"
        report += rank_data['top_3_str'] + "\n"
        if rank_data['industry_avg_growth'] is not None:
            report += f"* میانگین رشد درآمد صنعت: {rank_data['industry_avg_growth']:.2f}%\n"
        if rank_data['industry_avg_margin'] is not None:
            report += f"* میانگین حاشیه سود صنعت: {rank_data['industry_avg_margin']:.2f}%\n"
        
        return report
        
    def short_term_analysis(self, df, symbol):
        last_year, last_month = self.last_year_month
        start_year = last_year - 1 if last_month == 12 else last_year
        start_month = 1 if last_month == 12 else last_month + 1
        
        df_monthly = df[ 
            (df['symbol'] == symbol) & 
            (df['month'] != 0) & 
            (
                ((df['year'] == start_year) & (df['month'] >= start_month)) | 
                ((df['year'] == last_year) & (df['month'] <= last_month))
            )
        ].sort_values(['year', 'month'])
        
        industry = df[df['symbol'] == symbol]['industry'].iloc[0] if 'industry' in df.columns else "نامشخص"
        
        if df_monthly.empty or len(df_monthly) < 10:
            return f"📅 تحلیل کوتاه‌مدت (۱۲ ماه تا {last_year}/{last_month:02d}):\nداده کافی برای تحلیل وجود ندارد (حداقل ۱۰ ماه داده لازم است).\n"
        
        df_monthly['monthly_growth'] = df_monthly['sales_amount'].pct_change() * 100
        df_monthly['monthly_growth'] = df_monthly['monthly_growth'].fillna(0)
        
        df_monthly = df_monthly[df_monthly['monthly_growth'].abs() <= 1000]
        
        if df_monthly.empty:
            return f"📅 تحلیل کوتاه‌مدت (۱۲ ماه تا {last_year}/{last_month:02d}):\nداده‌های معتبر برای تحلیل وجود ندارد.\n"
        
        avg_monthly_growth = df_monthly['monthly_growth'].mean()
        
        top3_data = self.calculate_industry_monthly_top3(df, start_year, start_month, last_year, last_month, symbol, industry)
        
        report = f"📅 تحلیل کوتاه‌مدت (۱۲ ماه تا {last_year}/{last_month:02d}):\n"
        report += f"* میانگین رشد ماهانه: {avg_monthly_growth:.2f}%\n"
        report += top3_data['top_3_str'] + "\n"
        if top3_data['industry_avg_monthly_growth'] is not None:
            report += f"* میانگین رشد ماهانه صنعت: {top3_data['industry_avg_monthly_growth']:.2f}%\n"
        
        return report
        
    def compare_companies(self):
        compare_symbols = self.compare_symbols_var.get().strip().split(',')
        compare_symbols = [s.strip() for s in compare_symbols if s.strip()]
        
        if len(compare_symbols) < 2:
            messagebox.showwarning("هشدار", "لطفاً حداقل دو نماد برای مقایسه انتخاب کنید!")
            return
            
        self.report_text.delete(1.0, tk.END)
        self.report_text.insert(tk.END, "در حال مقایسه... لطفاً صبر کنید.\n")
        self.root.update()
        
        try:
            df = self.fetch_data()
            
            if df.empty:
                messagebox.showwarning("هشدار", "دیتابیس خالی است!")
                return
                
            invalid_symbols = [s for s in compare_symbols if s not in df['symbol'].unique()]
            if invalid_symbols:
                self.report_text.delete(1.0, tk.END)
                self.report_text.insert(tk.END, f"نمادهای {', '.join(invalid_symbols)} یافت نشدند.")
                return
                
            report = self.generate_comparison_report(df, compare_symbols)
            self.report_text.delete(1.0, tk.END)
            self.report_text.insert(tk.END, report)
            
            self.plot_comparison_data(df, compare_symbols)
            
        except Exception as e:
            messagebox.showerror("خطا", f"خطا در مقایسه شرکت‌ها:\n{str(e)}")
            self.report_text.delete(1.0, tk.END)
            self.report_text.insert(tk.END, "خطا در مقایسه شرکت‌ها")
            
    def generate_comparison_report(self, df, symbols):
        report = "📊 مقایسه شرکت‌ها\n\n"
        comparison_data = []
        
        for symbol in symbols:
            df_symbol = df[(df['symbol'] == symbol) & (df['month'] == 0)].sort_values('year')
            
            if df_symbol.empty:
                comparison_data.append({
                    'symbol': symbol,
                    'industry': 'نامشخص',
                    'avg_revenue_growth': None,
                    'avg_profit_margin': None,
                    'cagr_revenue': None,
                    'cagr_profit': None
                })
                continue
                
            df_symbol['revenue_growth'] = df_symbol['revenue'].pct_change() * 100
            df_symbol['profit_margin'] = (df_symbol['net_profit'] / df_symbol['revenue'].replace(0, np.nan)) * 100
            df_symbol['revenue_growth'] = df_symbol['revenue_growth'].fillna(0)
            df_symbol['profit_margin'] = df_symbol['profit_margin'].fillna(0)
            
            df_symbol = df_symbol[
                (df_symbol['revenue_growth'].abs() <= 1000) & 
                (df_symbol['profit_margin'].abs() <= 1000)
            ]
            
            industry = df_symbol['industry'].iloc[0] if 'industry' in df_symbol.columns else "نامشخص"
            avg_revenue_growth = df_symbol['revenue_growth'].mean() if not df_symbol.empty else None
            avg_profit_margin = df_symbol['profit_margin'].mean() if not df_symbol.empty else None
            cagr_revenue = self.calculate_cagr(df_symbol['revenue']) if not df_symbol.empty else None
            cagr_profit = self.calculate_cagr(df_symbol['net_profit']) if not df_symbol.empty else None
            
            comparison_data.append({
                'symbol': symbol,
                'industry': industry,
                'avg_revenue_growth': avg_revenue_growth,
                'avg_profit_margin': avg_profit_margin,
                'cagr_revenue': cagr_revenue,
                'cagr_profit': cagr_profit
            })
        
        report += "مقایسه معیارهای مالی:\n"
        report += f"{'نماد':<10} {'صنعت':<15} {'رشد درآمد (%)':<15} {'حاشیه سود (%)':<15} {'CAGR درآمد (%)':<15} {'CAGR سود (%)':<15}\n"
        report += "-" * 80 + "\n"
        
        for data in comparison_data:
            report += f"{data['symbol']:<10} {data['industry']:<15} "
            report += f"{data['avg_revenue_growth']:<15.2f}" if data['avg_revenue_growth'] is not None else f"{'N/A':<15}"
            report += f"{data['avg_profit_margin']:<15.2f}" if data['avg_profit_margin'] is not None else f"{'N/A':<15}"
            report += f"{data['cagr_revenue']:<15.2f}" if data['cagr_revenue'] is not None else f"{'N/A':<15}"
            report += f"{data['cagr_profit']:<15.2f}" if data['cagr_profit'] is not None else f"{'N/A':<15}"
            report += "\n"
        
        return report
        
    def plot_comparison_data(self, df, symbols):
        fig = make_subplots(rows=2, cols=1, subplot_titles=('مقایسه درآمد', 'مقایسه رشد درآمد'))
        
        for symbol in symbols:
            df_symbol = df[(df['symbol'] == symbol) & (df['month'] == 0)].sort_values('year')
            
            if df_symbol.empty:
                continue
                
            df_symbol['revenue_growth'] = df_symbol['revenue'].pct_change() * 100
            
            # نمودار درآمد
            fig.add_trace(
                go.Scatter(x=df_symbol['year'], y=df_symbol['revenue'], mode='lines+markers', name=f"{symbol} - درآمد"),
                row=1, col=1
            )
            
            # نمودار رشد درآمد
            fig.add_trace(
                go.Scatter(x=df_symbol['year'], y=df_symbol['revenue_growth'], mode='lines', name=f"{symbol} - رشد درآمد"),
                row=2, col=1
            )
        
        # تنظیم محورها
        fig.update_yaxes(title_text='درآمد (ریال)', row=1, col=1)
        fig.update_yaxes(title_text='رشد درآمد (%)', row=2, col=1)
        fig.update_xaxes(title_text='سال', row=1, col=1)
        fig.update_xaxes(title_text='سال', row=2, col=1)
        
        # تنظیم طرح کلی
        fig.update_layout(
            title_text='مقایسه شرکت‌ها',
            height=800,
            width=600,
            font_family='Vazir',
            showlegend=True
        )
        
        # تولید تصویر
        img_bytes = fig.to_image(format="png")
        img = Image.open(io.BytesIO(img_bytes))
        photo = ImageTk.PhotoImage(img)
        
        self.chart_label.config(image=photo)
        self.chart_label.image = photo
        
    def calculate_cagr(self, series):
        series = series[series > 0].dropna()
        if len(series) < 2:
            return 0
        start, end = series.iloc[0], series.iloc[-1]
        years = len(series) - 1
        if start <= 0 or years == 0:
            return 0
        return ((end / start) ** (1 / years) - 1) * 100
        
    def calculate_industry_rank(self, df, symbol, industry):
        df_industry = df[(df['industry'] == industry) & (df['month'] == 0)].copy()
        
        if df_industry.empty:
            return {
                'rank_str': "* رتبه در صنعت: داده‌ای برای محاسبه وجود ندارد.",
                'top_3_str': "* سه نماد برتر صنعت: داده‌ای در دسترس نیست.",
                'industry_avg_growth': None,
                'industry_avg_margin': None
            }
            
        # حذف داده‌های تکراری با گروه‌بندی
        df_industry = df_industry.groupby(['symbol', 'year']).first().reset_index()
        
        latest_year = df_industry['year'].max()
        previous_year = latest_year - 1
        
        df_latest = df_industry[df_industry['year'] == latest_year][['symbol', 'revenue', 'net_profit']]
        df_previous = df_industry[df_industry['year'] == previous_year][['symbol', 'revenue']]
        
        df_latest = df_latest.rename(columns={'revenue': 'revenue_latest', 'net_profit': 'net_profit_latest'})
        df_previous = df_previous.rename(columns={'revenue': 'revenue_previous'})
        
        df_merged = pd.merge(df_latest, df_previous, on='symbol', how='inner')
        
        if df_merged.empty:
            return {
                'rank_str': "* رتبه در صنعت: داده‌های کافی برای محاسبه وجود ندارد.",
                'top_3_str': "* سه نماد برتر صنعت: داده‌ای در دسترس نیست.",
                'industry_avg_growth': None,
                'industry_avg_margin': None
            }
        
        df_merged['revenue_growth'] = (df_merged['revenue_latest'] - df_merged['revenue_previous']) / df_merged['revenue_previous'].replace(0, np.nan) * 100
        df_merged['revenue_growth'] = df_merged['revenue_growth'].fillna(0)
        
        df_merged['profit_margin'] = (df_merged['net_profit_latest'] / df_merged['revenue_latest'].replace(0, np.nan)) * 100
        df_merged['profit_margin'] = df_merged['profit_margin'].fillna(0)
        
        # استفاده از وزن‌های سفارشی
        revenue_weight = self.revenue_weight_var.get()
        margin_weight = self.margin_weight_var.get()
        if revenue_weight + margin_weight != 1.0:
            revenue_weight = 0.6
            margin_weight = 0.4
            self.revenue_weight_var.set(0.6)
            self.margin_weight_var.set(0.4)
            messagebox.showwarning("هشدار", "وزن‌ها باید مجموعاً 1 باشند. وزن‌های پیش‌فرض (60% رشد درآمد، 40% حاشیه سود) استفاده شدند.")
        
        df_merged['score'] = revenue_weight * df_merged['revenue_growth'] + margin_weight * df_merged['profit_margin']
        
        df_merged['rank'] = df_merged['score'].rank(method='dense', ascending=False)
        
        print("Debug: df_merged in calculate_industry_rank")
        print(df_merged[['symbol', 'score', 'rank']])
        
        top_3 = df_merged.nlargest(3, 'score')['symbol'].tolist()
        top_3_str = ", ".join(top_3) if top_3 else "داده‌ای در دسترس نیست"
        
        industry_avg_growth = df_merged['revenue_growth'].mean()
        industry_avg_margin = df_merged['profit_margin'].mean()
        
        if symbol in df_merged['symbol'].values:
            rank = int(df_merged[df_merged['symbol'] == symbol]['rank'].iloc[0])
            total = len(df_merged)
            rank_str = f"* رتبه در صنعت: {rank} از {total} نماد"
        else:
            rank_str = "* رتبه در صنعت: نماد در داده‌ها یافت نشد."
        
        return {
            'rank_str': rank_str,
            'top_3_str': f"* سه نماد برتر صنعت: {top_3_str}",
            'industry_avg_growth': industry_avg_growth,
            'industry_avg_margin': industry_avg_margin
        }
        
    def calculate_industry_monthly_top3(self, df, start_year, start_month, last_year, last_month, symbol, industry):
        df_industry = df[
            (df['industry'] == industry) & 
            (df['month'] != 0) & 
            (
                ((df['year'] == start_year) & (df['month'] >= start_month)) | 
                ((df['year'] == last_year) & (df['month'] <= last_month))
            )
        ].copy()
        
        if df_industry.empty:
            return {
                'top_3_str': "* سه نماد برتر صنعت: داده‌ای در دسترس نیست.",
                'industry_avg_monthly_growth': None
            }
            
        growth_rates = {}
        for s in df_industry['symbol'].unique():
            df_s = df_industry[df_industry['symbol'] == s].sort_values(['year', 'month'])
            if len(df_s) >= 10:
                df_s['growth'] = df_s['sales_amount'].pct_change().fillna(0) * 100
                df_s = df_s[df_s['growth'].abs() <= 1000]
                if not df_s.empty:
                    growth_rates[s] = df_s['growth'].mean()
                    
        if not growth_rates:
            return {
                'top_3_str': "* سه نماد برتر صنعت: داده‌های معتبر وجود ندارد.",
                'industry_avg_monthly_growth': None
            }
            
        df_growth = pd.DataFrame.from_dict(growth_rates, orient='index', columns=['growth'])
        
        print("Debug: df_growth in calculate_industry_monthly_top3")
        print(df_growth)
        
        top_3 = df_growth.nlargest(3, 'growth').index.tolist()
        top_3_str = ", ".join(top_3) if top_3 else "داده‌ای در دسترس نیست"
        
        industry_avg_monthly_growth = df_growth['growth'].mean()
        
        return {
            'top_3_str': f"* سه نماد برتر صنعت: {top_3_str}",
            'industry_avg_monthly_growth': industry_avg_monthly_growth
        }
        
    def plot_data(self, df, symbol):
        df_symbol = df[(df['symbol'] == symbol) & (df['month'] == 0)].sort_values('year')
        
        if len(df_symbol) < 2:
            return
        
        # محاسبه رشد
        df_symbol['revenue_growth'] = df_symbol['revenue'].pct_change() * 100
        df_symbol['profit_growth'] = df_symbol['net_profit'].pct_change() * 100
        
        # ایجاد زیرنمودارها
        fig = make_subplots(rows=2, cols=1, subplot_titles=('روند درآمد و سود', 'روند رشد'), specs=[[{'secondary_y': True}], [{}]])
        
        # زیرنمودار اول: درآمد و سود
        fig.add_trace(go.Scatter(x=df_symbol['year'], y=df_symbol['revenue'], mode='lines+markers', name='درآمد'), row=1, col=1)
        fig.add_trace(go.Scatter(x=df_symbol['year'], y=df_symbol['net_profit'], mode='lines+markers', name='سود خالص'), row=1, col=1, secondary_y=True)
        
        # تنظیم محورها برای زیرنمودار اول
        fig.update_yaxes(title_text='درآمد (ریال)', row=1, col=1)
        fig.update_yaxes(title_text='سود خالص (ریال)', row=1, col=1, secondary_y=True)
        fig.update_xaxes(title_text='سال', row=1, col=1)
        
        # زیرنمودار دوم: روند رشد
        fig.add_trace(go.Scatter(x=df_symbol['year'], y=df_symbol['revenue_growth'], mode='lines', name='رشد درآمد'), row=2, col=1)
        fig.add_trace(go.Scatter(x=df_symbol['year'], y=df_symbol['profit_growth'], mode='lines', name='رشد سود'), row=2, col=1)
        
        # تنظیم محورها برای زیرنمودار دوم
        fig.update_yaxes(title_text='رشد (%)', row=2, col=1)
        fig.update_xaxes(title_text='سال', row=2, col=1)
        
        # تنظیم طرح کلی
        fig.update_layout(
            title_text=f'تحلیل مالی برای {symbol}',
            height=800,
            width=600,
            font_family='Vazir'
        )
        
        # تولید تصویر
        img_bytes = fig.to_image(format="png")
        img = Image.open(io.BytesIO(img_bytes))
        photo = ImageTk.PhotoImage(img)
        
        self.chart_label.config(image=photo)
        self.chart_label.image = photo
        
    def run(self):
        self.root.mainloop()
        
    def __del__(self):
        if self.conn:
            self.conn.close()

if __name__ == "__main__":
    analyzer = FinancialAnalyzer(DB_PATH)
    analyzer.run()