import tkinter as tk
from tkinter import ttk, messagebox
import tkinter.font as tkFont
import os
import sys
import json
import pandas as pd
from PIL import ImageTk, Image # Import Pillow for image handling

# --- Path Setup for Imports ---
current_file_dir = os.path.dirname(__file__)
project_root_path = os.path.abspath(os.path.join(current_file_dir, '..', '..'))
sys.path.insert(0, project_root_path)

# --- Import Core Functions ---
try:
    # Import necessary functions and data from main_processing_file
    # generate_charts is imported as it produces the PNGs
    from src.core.main_processing_file import fetch_data, dollar_rates, persian_names, format_with_comma, format_percentage, generate_charts, generate_summary_text, calculate_yearly_metrics, calculate_cagr, calculate_industry_averages, generate_warnings, generate_ranking, CHART_DIR # Import CHART_DIR
    # Import utilities for data formatting and company info
    from src.utils.utils import persian_number
    
    # Load companies data
    COMPANIES_JSON_PATH = os.path.join(project_root_path, 'src', 'configs', 'companies.json')
    with open(COMPANIES_JSON_PATH, 'r', encoding='utf-8') as f:
        ALL_COMPANIES_DATA = json.load(f)
    ALL_SYMBOLS = sorted(list(ALL_COMPANIES_DATA.keys()))
    
    # Database path
    DB_PATH = r'C:\Users\Administrator\Documents\codal_scrapper\src\db\financial_data4.db' 

    # Define quarter mapping for sorting
    QUARTER_SORT_MAP = {'بهار': 1, 'تابستان': 2, 'پاییز': 3, 'زمستان': 4} 

except ModuleNotFoundError as e:
    messagebox.showerror("Initialization Error", f"Failed to load core modules or data: {e}\n"
                                                 "Please ensure your project structure is correct and dependencies are installed.")
    sys.exit(1)
except FileNotFoundError as e:
    messagebox.showerror("Initialization Error", f"Required file not found: {e}\n"
                                                 "Please ensure 'companies.json' and 'financial_data4.db' exist in their correct paths.")
    sys.exit(1)
except Exception as e:
    messagebox.showerror("Initialization Error", f"An unexpected error occurred during initialization: {e}")
    sys.exit(1)

class FinancialDataApp:
    def __init__(self, master):
        self.master = master
        master.title("مدیریت گزارش‌های مالی")
        master.geometry("1400x900") # Increased size for better display
        
        # --- Font Configuration ---
        self.persian_font = tkFont.Font(family="B Nazanin", size=10)
        self.persian_font_bold = tkFont.Font(family="B Nazanin", size=10, weight="bold")

        style = ttk.Style()
        style.configure('.', font=self.persian_font)
        style.configure('Treeview.Heading', font=self.persian_font_bold)
        style.configure('TButton', font=self.persian_font)
        style.configure('TLabel', font=self.persian_font)
        style.configure('TCombobox', font=self.persian_font)
        style.configure('TNotebook.Tab', font=self.persian_font)

        # Configure columns for a responsive layout
        master.grid_columnconfigure(0, weight=1)
        master.grid_rowconfigure(1, weight=1)

        # --- Input Frame ---
        self.input_frame = ttk.Frame(master, padding="10")
        self.input_frame.grid(row=0, column=0, padx=10, pady=10, sticky="ew")
        self.input_frame.grid_columnconfigure(1, weight=1)

        ttk.Label(self.input_frame, text="نماد بورسی:").grid(row=0, column=0, padx=5, pady=5, sticky="w")

        self.symbol_var = tk.StringVar()
        self.symbol_entry = ttk.Combobox(self.input_frame, textvariable=self.symbol_var, values=ALL_SYMBOLS)
        self.symbol_entry.grid(row=0, column=1, padx=5, pady=5, sticky="ew")
        self.symbol_entry.bind("<Return>", self.display_data_event)
        self.symbol_entry.bind("<<ComboboxSelected>>", self.display_data_event)

        ttk.Button(self.input_frame, text="نمایش داده", command=self.display_data).grid(row=0, column=2, padx=5, pady=5)

        # --- Notebook for Tabs ---
        self.notebook = ttk.Notebook(master)
        self.notebook.grid(row=1, column=0, sticky="nsew", padx=10, pady=10)

        # 1. Summary Tab
        self.summary_tab = ttk.Frame(self.notebook)
        self.notebook.add(self.summary_tab, text="خلاصه تحلیل") # Analysis Summary
        self.summary_text_widget = tk.Text(self.summary_tab, wrap="word", font=self.persian_font, padx=10, pady=10)
        self.summary_text_widget.pack(fill="both", expand=True)
        self.summary_text_widget.tag_configure("bold", font=self.persian_font_bold) # For bold text in summary

        # 2. Yearly Data Tab
        self.yearly_tab = ttk.Frame(self.notebook)
        self.notebook.add(self.yearly_tab, text="گزارش سالانه") # Yearly Report
        self._setup_treeview(self.yearly_tab, "yearly_tree")

        # 3. Quarterly Data Tab
        self.quarterly_tab = ttk.Frame(self.notebook)
        self.notebook.add(self.quarterly_tab, text="گزارش فصلی") # Quarterly Report
        self._setup_treeview(self.quarterly_tab, "quarterly_tree")

        # 4. Monthly Data Tab
        self.monthly_tab = ttk.Frame(self.notebook)
        self.notebook.add(self.monthly_tab, text="گزارش ماهانه") # Monthly Report
        self._setup_treeview(self.monthly_tab, "monthly_tree")

        # 5. Charts Tab - Now displays Plotly-generated PNGs
        self.charts_tab = ttk.Frame(self.notebook)
        self.notebook.add(self.charts_tab, text="نمودارها")
        
        # Frame for chart controls (radio buttons for different chart types)
        self.chart_control_frame = ttk.Frame(self.charts_tab)
        self.chart_control_frame.pack(fill="x", padx=10, pady=5)
        
        ttk.Label(self.chart_control_frame, text="نوع نمودار:").pack(side="left", padx=5)
        
        # Mapping chart type values to their corresponding PNG filenames (from main_processing_file.py)
        # These keys must match what generate_charts returns
        self.chart_type_map = {
            "revenue": "yearly_revenue", # Key returned by generate_charts
            "profit": "yearly_profit",   # Key returned by generate_charts
            "growth": "yearly_growth"    # Key returned by generate_charts
        }
        
        self.chart_type_var = tk.StringVar(value="revenue") # Default chart type
        chart_options = [
            ("درآمد", "revenue"),
            ("سود خالص", "profit"),
            ("رشد", "growth")
        ]
        
        for text, value in chart_options:
            ttk.Radiobutton(self.chart_control_frame, text=text, 
                            variable=self.chart_type_var, value=value,
                            command=self.update_chart_display).pack(side="left", padx=5)
        
        # Label to display the chart image
        self.chart_label = ttk.Label(self.charts_tab) 
        self.chart_label.pack(fill="both", expand=True, padx=10, pady=10)
        self.chart_image_ref = None # Keep a reference to prevent garbage collection

        self.status_label = ttk.Label(master, text="آماده", foreground="blue")
        self.status_label.grid(row=2, column=0, sticky="ew", padx=10, pady=5)

    def _setup_treeview(self, parent_frame, tree_name):
        tree_frame = ttk.Frame(parent_frame)
        tree_frame.pack(fill="both", expand=True)

        tree = ttk.Treeview(tree_frame, show="headings")
        tree.pack(side="left", fill="both", expand=True)

        scrollbar = ttk.Scrollbar(tree_frame, orient="vertical", command=tree.yview)
        scrollbar.pack(side="right", fill="y")
        tree.configure(yscrollcommand=scrollbar.set)

        setattr(self, tree_name, tree)

    def display_data_event(self, event):
        self.display_data()

    def update_chart_display(self):
        """
        Updates the displayed chart image based on the selected chart type.
        This function now loads a pre-generated PNG.
        """
        symbol = self.symbol_var.get().strip().upper()
        
        # Check if charts were successfully generated and stored in _last_generated_charts
        if not symbol or not hasattr(self, '_last_generated_charts') or not self._last_generated_charts:
            print(f"DEBUG: No symbol selected or charts not generated yet. _last_generated_charts: {getattr(self, '_last_generated_charts', 'N/A')}")
            self.chart_label.config(text="نموداری برای نمایش وجود ندارد. ابتدا نماد را انتخاب کنید.", image='')
            self.chart_image_ref = None
            return

        selected_chart_type_key = self.chart_type_var.get()
        chart_key_in_paths = self.chart_type_map.get(selected_chart_type_key) # Get the actual key from map
        
        img_path = self._last_generated_charts.get(chart_key_in_paths)

        print(f"DEBUG: Attempting to display chart for symbol: {symbol}, type: {selected_chart_type_key}, mapped key: {chart_key_in_paths}")
        print(f"DEBUG: Full chart_paths dict: {self._last_generated_charts}")
        print(f"DEBUG: Image path to load: {img_path}")
        print(f"DEBUG: Does image file exist?: {os.path.exists(img_path) if img_path else 'N/A'}")

        if img_path and os.path.exists(img_path):
            try:
                original_image = Image.open(img_path)
                
                # Resize image to fit within the tab
                # Get current size of the chart_label's parent (charts_tab)
                # Use winfo_width/height after master.update_idletasks() for accurate size
                self.master.update_idletasks() 
                max_width = self.charts_tab.winfo_width() - 20 # Subtract padding
                max_height = self.charts_tab.winfo_height() - self.chart_control_frame.winfo_height() - 20 # Subtract control frame height and padding
                
                if max_width <= 0 or max_height <= 0: # Fallback if tab size not yet determined or too small
                    print(f"DEBUG: Charts tab size not yet determined or too small: {max_width}x{max_height}. Using default fallback size.")
                    max_width = 1200
                    max_height = 700

                original_width, original_height = original_image.size
                
                ratio = min(max_width / original_width, max_height / original_height)
                new_width = int(original_width * ratio)
                new_height = int(original_height * ratio)
                
                resized_image = original_image.resize((new_width, new_height), Image.Resampling.LANCZOS)
                
                self.chart_image_ref = ImageTk.PhotoImage(resized_image)
                self.chart_label.config(image=self.chart_image_ref, text="") # Clear text if image is loaded
                self.chart_label.image = self.chart_image_ref # Keep reference
                print(f"DEBUG: Successfully loaded and displayed chart: {img_path}")
            except FileNotFoundError:
                print(f"ERROR: Chart file not found at: {img_path}")
                self.chart_label.config(text="نمودار یافت نشد. فایل تصویر موجود نیست.", image='')
                self.chart_image_ref = None
            except Exception as e:
                print(f"ERROR: Error loading or displaying chart {img_path}: {e}")
                self.chart_label.config(text=f"خطا در بارگذاری نمودار: {e}", image='')
                self.chart_image_ref = None
        else:
            print(f"DEBUG: Chart path is invalid or file does not exist: {img_path}")
            self.chart_label.config(text="نموداری برای نمایش وجود ندارد یا فایل آن پیدا نشد.", image='')
            self.chart_image_ref = None

    def display_data(self):
        symbol = self.symbol_var.get().strip().upper()
        if not symbol:
            messagebox.showwarning("ورودی نامعتبر", "لطفاً نماد بورسی را وارد کنید.")
            return

        if symbol not in ALL_SYMBOLS:
            messagebox.showwarning("نماد نامعتبر", f"نماد '{symbol}' یافت نشد. لطفاً از لیست انتخاب کنید یا نماد صحیح را وارد کنید.")
            return

        self.status_label.config(text=f"در حال واکشی داده برای {symbol}...", foreground="orange")
        self.master.update_idletasks()

        try:
            # Fetch raw data from the database
            df_yearly_raw, df_quarterly_raw, df_monthly_raw = fetch_data(DB_PATH, symbol=symbol)

            # Filter and prepare data for display and analysis
            df_yearly_symbol = df_yearly_raw[df_yearly_raw['symbol'] == symbol].copy()
            df_quarterly_symbol = df_quarterly_raw[df_quarterly_raw['symbol'] == symbol].copy()
            df_monthly_symbol = df_monthly_raw[df_monthly_raw['symbol'] == symbol].copy()

            # --- 1. Data Ordering (Sorting) ---
            # Sort Yearly data by year (descending)
            df_yearly_symbol = df_yearly_symbol.sort_values('year', ascending=False)

            # Sort Quarterly data by year (descending) and then by quarter (descending)
            if 'quarter' in df_quarterly_symbol.columns:
                df_quarterly_symbol['quarter_sort_key'] = df_quarterly_symbol['quarter'].map(QUARTER_SORT_MAP)
                df_quarterly_symbol = df_quarterly_symbol.sort_values(['year', 'quarter_sort_key'], ascending=[False, False]).drop(columns=['quarter_sort_key'])
            else:
                df_quarterly_symbol = df_quarterly_symbol.sort_values('year', ascending=False) # Fallback if 'quarter' column is missing

            # Sort Monthly data by year (descending) and then by month (descending)
            df_monthly_symbol = df_monthly_symbol.sort_values(['year', 'month'], ascending=[False, False])

            # Display sorted data in Treeviews
            self._display_dataframe(self.yearly_tree, df_yearly_symbol, "yearly")
            self._display_dataframe(self.quarterly_tree, df_quarterly_symbol, "quarterly")
            self._display_dataframe(self.monthly_tree, df_monthly_symbol, "monthly")

            # --- 2. Generate and Display Summary Text ---
            industry = ALL_COMPANIES_DATA.get(symbol, {}).get('industry', 'نامشخص') # Get industry from loaded data
            
            # Recalculate yearly metrics for summary and charts
            # It's crucial that df_yearly_raw contains all necessary columns for these calculations
            df_yearly_calc = calculate_yearly_metrics(df_yearly_raw) 
            
            symbol_data_latest = df_yearly_calc[df_yearly_calc['symbol'] == symbol].sort_values('year', ascending=True).iloc[-1] if not df_yearly_calc.empty else None
            
            cagr_results = {}
            if symbol_data_latest is not None:
                df_symbol_only_for_cagr = df_yearly_calc[df_yearly_calc['symbol'] == symbol]
                cagr_results['revenue'] = calculate_cagr(df_symbol_only_for_cagr, 'revenue')
                cagr_results['net_profit'] = calculate_cagr(df_symbol_only_for_cagr, 'net_profit')

            # Fetch industry data for averages and ranking
            df_industry_yearly_raw, _, _ = fetch_data(DB_PATH, industry=industry)
            df_industry_yearly_calc = calculate_yearly_metrics(df_industry_yearly_raw)
            
            industry_metrics_to_avg = ['profit_margin', 'revenue_growth', 'profit_growth']
            industry_averages = calculate_industry_averages(df_industry_yearly_calc, industry_metrics_to_avg)
            
            warnings_latest = generate_warnings(symbol_data_latest) if symbol_data_latest is not None else "N/A"
            ranking_results = generate_ranking(df_industry_yearly_calc, symbol)

            summary_text = generate_summary_text(
                symbol_data_latest, cagr_results, warnings_latest, 
                industry_averages, ranking_results, symbol, industry
            )
            
            self.summary_text_widget.delete(1.0, tk.END) # Clear previous text
            # Simple bolding: assumes lines starting and ending with ** are headers
            lines = summary_text.split('\n')
            for line in lines:
                if line.strip().startswith('**') and line.strip().endswith('**'):
                    clean_line = line.strip().replace('**', '') # Remove **
                    self.summary_text_widget.insert(tk.END, clean_line + '\n', "bold")
                else:
                    self.summary_text_widget.insert(tk.END, line + '\n')


            # --- 3. Generate and Display Charts ---
            # Generate charts using Plotly and save them as PNGs.
            # This function is in main_processing_file.py and saves to CHART_DIR.
            print(f"DEBUG: Calling generate_charts for symbol: {symbol}")
            self._last_generated_charts = generate_charts(df_yearly_calc, symbol) # Store chart paths
            print(f"DEBUG: generate_charts returned: {self._last_generated_charts}")
            
            # Now display the chart based on the default/selected type
            self.update_chart_display()


            self.status_label.config(text=f"داده برای {symbol} نمایش داده شد.", foreground="green")

        except Exception as e:
            messagebox.showerror("خطا در واکشی داده", f"خطا در واکشی یا نمایش داده برای نماد '{symbol}':\n{e}")
            print(f"ERROR in display_data for {symbol}: {e}") # Log the error
            self.status_label.config(text=f"خطا برای {symbol}", foreground="red")
            # In case of error, clear chart area and show error message
            if hasattr(self, 'chart_label'): # Check if chart_label exists before configuring
                self.chart_label.config(text=f"خطا در بارگذاری داده: {str(e)}", image='')
                self.chart_image_ref = None # Clear image reference
            
            # Clear summary text
            self.summary_text_widget.delete(1.0, tk.END)
            self.summary_text_widget.insert(tk.END, f"خطا در بارگذاری داده: {str(e)}")


    def _display_dataframe(self, tree, df, report_type):
        # Clear existing data
        for item in tree.get_children():
            tree.delete(item)

        if df.empty:
            tree["columns"] = ["No Data"]
            tree.heading("No Data", text="هیچ داده‌ای یافت نشد.")
            tree.column("No Data", width=200, anchor="center")
            return

        columns = df.columns.tolist()
        tree["columns"] = columns
        
        for col in columns:
            persian_col_name = persian_names.get(col, col)
            tree.heading(col, text=persian_col_name)
            
            if col in ['symbol', 'industry', 'year', 'month', 'quarter']:
                tree.column(col, width=80, anchor="center")
            elif report_type == "monthly" and col == "monthly_sales":
                tree.column(col, width=150, anchor="center")
            elif report_type == "yearly" and col in ['revenue', 'net_profit', 'revenue_usd']:
                tree.column(col, width=150, anchor="center")
            elif report_type == "yearly" and col in ['revenue_growth', 'profit_growth', 'profit_margin', 'cost_ratio', 'revenue_usd_growth']:
                 tree.column(col, width=120, anchor="center")
            else:
                tree.column(col, width=100, anchor="center")

        for index, row in df.iterrows():
            display_values = []
            for col in columns:
                value = row[col]
                if col in ['revenue', 'cost', 'net_profit', 'monthly_sales', 'revenue_usd']:
                    display_values.append(format_with_comma(value))
                elif col in ['revenue_growth', 'profit_growth', 'profit_margin', 'cost_ratio', 'revenue_usd_growth']:
                    display_values.append(format_percentage(value))
                elif col in ['year', 'month']:
                    display_values.append(persian_number(int(value)) if pd.notna(value) else '')
                elif col == 'quarter':
                    display_values.append(value if pd.notna(value) else '')
                else:
                    display_values.append(value)
            tree.insert("", "end", values=display_values)

if __name__ == "__main__":
    root = tk.Tk()
    app = FinancialDataApp(root)
    root.mainloop()
