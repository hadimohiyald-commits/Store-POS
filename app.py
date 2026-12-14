import streamlit as st
import pandas as pd
from datetime import datetime
import gspread
from google.oauth2.service_account import Credentials

st.set_page_config(page_title="نظام الكاشير والإدارة السحابي", layout="wide")

if 'role' not in st.session_state:
    st.session_state.role = None

if st.session_state.role is None:
    st.title("🔒 نظام إدارة المحل — تسجيل الدخول")
    st.write("الرجاء إدخال الرمز السري للمتابعة:")
    pin = st.text_input("الرمز السري:", type="password")
    if st.button("دخول", type="primary"):
        if pin == "1111":
            st.session_state.role = "cashier"
            st.rerun()
        elif pin == "1234":
            st.session_state.role = "admin"
            st.rerun()
        else:
            st.error("❌ الرمز السري غير صحيح!")
    st.stop()

@st.cache_resource
def get_sheets():
    scopes = ["https://googleapis.com", "https://googleapis.com"]
    creds = Credentials.from_service_account_info(st.secrets["gcp_service_account"], scopes=scopes)
    client = gspread.authorize(creds)
    workbook = client.open("Store_Database")
    return workbook.worksheet("Inventory"), workbook.worksheet("Sales")

inv_sheet, sales_sheet = get_sheets()

def load_inventory():
    return pd.DataFrame(inv_sheet.get_all_records())

def save_inventory(df):
    inv_sheet.clear()
    inv_sheet.update([df.columns.values.tolist()] + df.fillna(0).values.tolist())

def load_sales():
    data = sales_sheet.get_all_records()
    if not data:
        return pd.DataFrame(columns=["رقم_الفاتورة", "اليوم", "الوقت", "المنتج", "الكمية", "سعر_البيع", "المجموع", "الربح"])
    return pd.DataFrame(data)

def save_sales(sdf):
    sales_sheet.clear()
    sales_sheet.update([sdf.columns.values.tolist()] + sdf.fillna("").values.tolist())

def get_next_invoice_id():
    sdf = load_sales()
    if not sdf.empty and 'رقم_الفاتورة' in sdf.columns:
        return int(pd.to_numeric(sdf['رقم_الفاتورة'], errors='coerce').max()) + 1
    return 1001

def log_sale(items_list):
    now = datetime.now()
    inv_id = get_next_invoice_id()
    rows = [[inv_id, now.strftime("%Y-%m-%d"), now.strftime("%H:%M:%S"), it['name'], it['qty'], it['price'], it['total'], it['profit']] for it in items_list]
    sales_sheet.append_rows(rows)
    return inv_id

df = load_inventory()
name_col, orig_qty_col, qty_col, wholesale_col, retail_col = df.columns[0], df.columns[1], df.columns[2], df.columns[3], df.columns[4]
for c in [qty_col, orig_qty_col]: df[c] = pd.to_numeric(df[c], errors='coerce').fillna(0).astype(int)
for c in [wholesale_col, retail_col]: df[c] = pd.to_numeric(df[c], errors='coerce').fillna(0.0)

def update_totals(dataframe):
    if len(dataframe.columns) > 5: dataframe[dataframe.columns[5]] = dataframe[qty_col] * dataframe[wholesale_col]
    if len(dataframe.columns) > 6: dataframe[dataframe.columns[6]] = dataframe[qty_col] * dataframe[retail_col]
    return dataframe

if 'cart' not in st.session_state: st.session_state.cart = []

st.sidebar.title("🧭 القائمة الرئيسية")
if st.sidebar.button("🚪 تسجيل الخروج"):
    st.session_state.role = None
    st.rerun()

if st.session_state.role == "cashier":
    st.sidebar.info("الصلاحية: كاشير")
    page = "🛒 شاشة الكاشير (البيع)"
else:
    st.sidebar.success("الصلاحية: مالك (أدمن)")
    page = st.sidebar.radio("اختر الصفحة:", ["🛒 شاشة الكاشير (البيع)", "➕ إضافة وتعديل البضاعة", "📦 المخزون والنواقص", "👑 صفحة المالك (الأدمن)"])
if page == "🛒 شاشة الكاشير (البيع)":
    st.title("🛒 نظام الكاشير ونقاط البيع")
    col1, col2 = st.columns([1.1, 1.3])
    with col1:
        st.subheader("🔍 بحث سريع وإضافة للفاتورة")
        hide_out = st.checkbox("إخفاء الأصناف المنتهية (الكمية 0)", value=True)
        fdf = (df[df[qty_col] > 0] if hide_out else df).dropna(subset=[name_col])
        opts = [f"{r[name_col]} | (المتوفر: {r[qty_col]} • السعر: {r[retail_col]} ₪)" for _, r in fdf.iterrows()]
        omap = dict(zip(opts, fdf[name_col]))
        if opts:
            sel_prod = omap[st.selectbox("اكتب أي جزء من اسم المنتج:", opts)]
            row = df[df[name_col] == sel_prod].iloc[0]
            aq, rp, wp = int(row[qty_col]), float(row[retail_col]), float(row[wholesale_col])
            if aq > 0:
                sq = st.number_input("الكمية المباعة:", min_value=1, max_value=aq, value=1)
                st.write(f"**سعر السطر:** {sq * rp} شيكل")
                if st.button("⬇️ أضف للسلة", use_container_width=True):
                    for it in st.session_state.cart:
                        if it['name'] == sel_prod:
                            if it['qty'] + sq <= aq:
                                it['qty'] += sq; it['total'] = it['qty'] * rp; it['profit'] = it['qty'] * (rp - wp)
                            break
                    else:
                        st.session_state.cart.append({"name": sel_prod, "qty": sq, "price": rp, "total": sq * rp, "profit": sq * (rp - wp)})
                    st.rerun()
    with col2:
        st.subheader("🧾 فاتورة الزبون الحالية")
        if st.session_state.cart:
            cdf = pd.DataFrame(st.session_state.cart)
            st.table(cdf[["name", "qty", "price", "total"]].rename(columns={"name": "الصنف", "qty": "الكمية", "price": "السعر", "total": "المجموع"}))
            rem = st.selectbox("حذف صنف من الفاتورة:", ["---"] + [i['name'] for i in st.session_state.cart])
            if rem != "---" and st.button("❌ إزالة الصنف"):
                st.session_state.cart = [i for i in st.session_state.cart if i['name'] != rem]; st.rerun()
            st.markdown(f"## 💵 الإجمالي المطلوب: **{sum(i['total'] for i in st.session_state.cart)} شيكل**")
            c1, c2 = st.columns(2)
            if c1.button("✅ إتمام الفاتورة والخصم", type="primary", use_container_width=True):
                for it in st.session_state.cart:
                    idx = df[df[name_col] == it['name']].index[0]
                    df.at[idx, qty_col] = max(0, df.at[idx, qty_col] - it['qty'])
                df = update_totals(df); save_inventory(df)
                inv_num = log_sale(st.session_state.cart); st.session_state.cart = []
                st.success(f"تم تسجيل الفاتورة (#{inv_num}) وحفظها بالسحابة!"); st.rerun()
            if c2.button("🗑️ إفراغ السلة", use_container_width=True):
                st.session_state.cart = []; st.rerun()
        else:
            st.info("السلة فارغة.")

elif page == "➕ إضافة وتعديل البضاعة":
    st.title("➕ إدارة البضاعة (إضافة / تعديل / حذف)")
    t1, t2, t3 = st.tabs(["📝 إدخال أصناف جديدة", "🔄 زيادة كمية صنف", "✏️ تعديل أو حذف بضاعة"])
    with t1:
        tmpl = pd.DataFrame({"اسم الصنف": ["", "", "", ""], "الكمية": [0, 0, 0, 0], "سعر الجملة": [0.0, 0.0, 0.0, 0.0], "سعر المفرق": [0.0, 0.0, 0.0, 0.0]})
        ed = st.data_editor(tmpl, num_rows="dynamic", use_container_width=True)
        if st.button("💾 حفظ الأصناف الجديدة", type="primary"):
            val = ed[ed["اسم الصنف"].str.strip() != ""]
            if not val.empty:
                recs = []
                for _, r in val.iterrows():
                    q, w, ret = int(r["الكمية"]), float(r["سعر الجملة"]), float(r["سعر المفرق"])
                    nr = {col: 0 for col in df.columns}
                    nr[name_col], nr[orig_qty_col], nr[qty_col], nr[wholesale_col], nr[retail_col] = r["اسم الصنف"].strip(), q, q, w, ret
                    recs.append(nr)
                df = update_totals(pd.concat([df, pd.DataFrame(recs)], ignore_index=True))
                save_inventory(df); st.success(f"تمت إضافة {len(recs)} صنفاً!"); st.rerun()
    with t2:
        ex = st.selectbox("اختر الصنف:", df[name_col].dropna().tolist())
        idx = df[df[name_col] == ex].index[0]
        c1, c2, c3 = st.columns(3)
        aq = c1.number_input("الكمية المضافة:", min_value=0, value=10)
        nw = c2.number_input("سعر الجملة:", min_value=0.0, value=float(df.at[idx, wholesale_col]))
        nr_p = c3.number_input("سعر المفرق:", min_value=0.0, value=float(df.at[idx, retail_col]))
        if st.button("✅ تحديث الكمية والأسعار", type="primary"):
            df.at[idx, qty_col] = int(df.at[idx, qty_col]) + aq
            df.at[idx, orig_qty_col] = int(df.at[idx, orig_qty_col]) + aq
            df.at[idx, wholesale_col], df.at[idx, retail_col] = nw, nr_p
            df = update_totals(df); save_inventory(df); st.success(f"تم تحديث ({ex})!"); st.rerun()
    with t3:
        st.info("💡 اضغط مرتين على أي خلية لتعديلها، أو حدد السطر واضغط Delete لحذفه، ثم اضغط حفظ التعديلات.")
        edited_inv = st.data_editor(df, num_rows="dynamic", use_container_width=True, key="inv_editor")
        if st.button("💾 حفظ جميع التعديلات على الجدول", type="primary"):
            save_inventory(update_totals(edited_inv)); st.success("تم حفظ التعديلات!"); st.rerun()

elif page == "📦 المخزون والنواقص":
    st.title("📦 إدارة المخزون والنواقص")
    low = df[df[qty_col] < 5]
    if not low.empty:
        st.warning(f"⚠️ يوجد {len(low)} أصناف كميتها أقل من 5 قطع:")
        with st.expander("عرض قائمة النواقص"): st.dataframe(low, use_container_width=True)
    st.dataframe(df, use_container_width=True)

elif page == "👑 صفحة المالك (الأدمن)":
    st.title("👑 لوحة تحكم المالك وإدارة الفواتير")
    tw, tr = (df[qty_col] * df[wholesale_col]).sum(), (df[qty_col] * df[retail_col]).sum()
    m1, m2, m3 = st.columns(3)
    m1.metric("رأس مال البضاعة (جملة)", f"{tw:,.1f} ₪"); m2.metric("قيمة البضاعة (مفرق)", f"{tr:,.1f} ₪"); m3.metric("صافي الربح المتوقع", f"{tr - tw:,.1f} ₪")
    st.divider()
    sdf = load_sales()
    if not sdf.empty:
        td, ti, tt = st.tabs(["📅 إحصائيات كل يوم لحال", "🧾 إدارة الفواتير (تعديل/حذف)", "🏆 أكثر الأصناف مبيعاً"])
        with td:
            ds = sdf.groupby('اليوم').agg(عدد_الفواتير=('رقم_الفاتورة', 'nunique'), القطع_المباعة=('الكمية', 'sum'), إجمالي_المبيعات=('المجموع', 'sum'), صافي_الربح=('الربح', 'sum')).reset_index().sort_values(by='اليوم', ascending=False)
            st.dataframe(ds, use_container_width=True)
            sday = st.selectbox("اختر يوماً لعرض تفاصيله:", ds['اليوم'].tolist())
            dd = sdf[sdf['اليوم'] == sday]
            d1, d2, d3 = st.columns(3)
            d1.metric(f"مبيعات ({sday})", f"{dd['المجموع'].sum():,.1f} ₪"); d2.metric(f"أرباح ({sday})", f"{dd['الربح'].sum():,.1f} ₪"); d3.metric("عدد الفواتير", f"{dd['رقم_الفاتورة'].nunique()}")
            st.dataframe(dd.groupby('المنتج').agg(الكمية=('الكمية', 'sum'), الإجمالي=('المجموع', 'sum'), الربح=('الربح', 'sum')).reset_index(), use_container_width=True)
        with ti:
            st.subheader("🧾 تعديل أو حذف الفواتير السابقة")
            all_ids = sorted(sdf['رقم_الفاتورة'].unique().tolist(), reverse=True)
            sel_inv = st.selectbox("اختر رقم الفاتورة للتحكم بها:", all_ids)
            ir = sdf[sdf['رقم_الفاتورة'] == sel_inv]
            st.write(f"📅 **التاريخ:** {ir['اليوم'].iloc[0]} ({ir['الوقت'].iloc[0]}) | 💵 **الإجمالي:** {ir['المجموع'].sum()} ₪ | 📈 **الربح:** {ir['الربح'].sum()} ₪")
            st.table(ir[['المنتج', 'الكمية', 'سعر_البيع', 'المجموع', 'الربح']])
            col_a, col_b = st.columns(2)
            with col_a:
                st.write("**➕ إضافة صنف منسي لهذه الفاتورة:**")
                add_p = st.selectbox("اختر الصنف:", df[name_col].dropna().tolist(), key="add_inv_p")
                add_q = st.number_input("الكمية:", min_value=1, value=1, key="add_inv_q")
                if st.button("إضافة للفاتورة وخصم من المخزن"):
                    p_row = df[df[name_col] == add_p].iloc[0]
                    if int(p_row[qty_col]) >= add_q:
                        rp, wp = float(p_row[retail_col]), float(p_row[wholesale_col])
                        new_line = pd.DataFrame([{"رقم_الفاتورة": sel_inv, "اليوم": ir['اليوم'].iloc[0], "الوقت": ir['الوقت'].iloc[0], "المنتج": add_p, "الكمية": add_q, "سعر_البيع": rp, "المجموع": add_q*rp, "الربح": add_q*(rp-wp)}])
                        save_sales(pd.concat([sdf, new_line], ignore_index=True))
                        idx = df[df[name_col] == add_p].index[0]
                        df.at[idx, qty_col] -= add_q
                        save_inventory(update_totals(df))
                        st.success("تمت إضافة الصنف للفاتورة وتحديث المخزن!"); st.rerun()
                    else:
                        st.error("الكمية غير متوفرة بالمخزن!")
            with col_b:
                st.write("**🗑️ حذف صنف أو إلغاء الفاتورة بالكامل:**")
                del_p = st.selectbox("حذف صنف واحد من الفاتورة:", ["---"] + ir['المنتج'].tolist())
                if del_p != "---" and st.button("❌ حذف هذا الصنف وإرجاعه للمخزن"):
                    row_to_del = ir[ir['المنتج'] == del_p].iloc[0]
                    if del_p in df[name_col].values:
                        idx = df[df[name_col] == del_p].index[0]
                        df.at[idx, qty_col] += int(row_to_del['الكمية'])
                        save_inventory(update_totals(df))
                    save_sales(sdf.drop(row_to_del.name))
                    st.success("تم حذف الصنف وإرجاع كميته للمخزن!"); st.rerun()
            st.write("---")
            if st.button("🚨 إلغاء وحذف الفاتورة بالكامل (وإرجاع كل بضاعتها للمخزن)", type="primary"):
                for _, r_del in ir.iterrows():
                    if r_del['المنتج'] in df[name_col].values:
                        idx = df[df[name_col] == r_del['المنتج']].index[0]
                        df.at[idx, qty_col] += int(r_del['الكمية'])
save_inventory(update_totals(df))
                    save_sales(sdf[sdf['رقم_الفاتورة'] != sel_inv])
                    st.success(f"تم إلغاء الفاتورة #{sel_inv} وإرجاع جميع الأصناف للمخزون!"); st.rerun()
        with tt:
            tp = sdf.groupby('المنتج').agg(القطع=('الكمية', 'sum'), الدخل=('المجموع', 'sum'), الربح=('الربح', 'sum')).reset_index().sort_values(by='القطع', ascending=False)
            st.bar_chart(tp.set_index('المنتج')['القطع'].head(10))
            st.dataframe(tp, use_container_width=True)
    else:
        st.info("لا توجد مبيعات مسجلة بعد.")
