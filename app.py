
import streamlit as st
import pandas as pd
import os
from datetime import date, timedelta
from db import init, list_accounts, list_locations, list_counterparties, add_counterparty, add_location, add_account, add_transaction, recent_transactions, pl_by_week, ap_balances, sales_by_method, get_account_id

st.set_page_config(page_title="50nine Accounts", page_icon="📊", layout="wide")

APP_PASSWORD = os.environ.get("APP_PASSWORD", "").strip()
if APP_PASSWORD:
    if "authed" not in st.session_state:
        st.session_state.authed = False
    if not st.session_state.authed:
        st.title("50nine Accounts")
        pw = st.text_input("Enter password", type="password")
        if st.button("Login"):
            if pw == APP_PASSWORD:
                st.session_state.authed = True
                st.experimental_rerun()
            else:
                st.error("Wrong password")
        st.stop()

first_time = init()
st.title("📊 50nine Weekly Accounts")

tabs = st.tabs(["Add Voucher", "Weekly Report", "Liabilities", "Sales by Method", "Recent", "Settings"])

with tabs[0]:
    st.subheader("Add Voucher")
    voucher_type = st.selectbox("Voucher type", ["Sale","Purchase","Payment to Supplier","Wages","Journal"])
    col1,col2,col3 = st.columns(3)
    with col1:
        tx_date = st.date_input("Date", value=date.today())
        amount = st.number_input("Amount", min_value=0.0, step=1.0, format="%.2f")
        method = st.selectbox("Method", ["bank","card","cash","delivery","-"]) if voucher_type in ["Sale","Payment to Supplier","Wages"] else st.selectbox("Method", ["-"])
    with col2:
        locations = list_locations()
        loc_name_to_id = {"(none)": None}
        for lid, lname in locations:
            loc_name_to_id[lname] = lid
        location_name = st.selectbox("Location", list(loc_name_to_id.keys()), index=1 if len(loc_name_to_id)>1 else 0)
        location_id = loc_name_to_id[location_name]
        cps = list_counterparties("supplier") if voucher_type in ["Purchase","Payment to Supplier"] else list_counterparties()
        cp_name_to_id = {"(none)": None}
        for cid, cname, _ in cps:
            cp_name_to_id[cname] = cid
        counterparty_name = st.selectbox("Counterparty", list(cp_name_to_id.keys()))
        counterparty_id = cp_name_to_id[counterparty_name]
    with col3:
        description = st.text_input("Description", placeholder="Optional")
        ref = st.text_input("Ref / Invoice #", placeholder="Optional")
    if st.button("Save Voucher", type="primary", use_container_width=True):
        if amount <= 0:
            st.error("Amount must be greater than zero.")
        else:
            debit_id = credit_id = None
            if voucher_type == "Sale":
                if method == "cash":
                    debit_id = get_account_id("Cash")
                elif method == "card":
                    debit_id = get_account_id("Card Clearing")
                elif method == "delivery":
                    debit_id = get_account_id("Uber Eats Wallet")
                else:
                    debit_id = get_account_id("Bank")
                credit_id = get_account_id("Sales")
            elif voucher_type == "Purchase":
                debit_id = get_account_id("Purchases/COGS")
                if method in ("cash","card","bank"):
                    credit_id = get_account_id("Cash") if method=="cash" else (get_account_id("Card Clearing") if method=="card" else get_account_id("Bank"))
                else:
                    credit_id = get_account_id("Accounts Payable")
            elif voucher_type == "Payment to Supplier":
                debit_id = get_account_id("Accounts Payable")
                credit_id = get_account_id("Cash") if method=="cash" else (get_account_id("Card Clearing") if method=="card" else get_account_id("Bank"))
            elif voucher_type == "Wages":
                debit_id = get_account_id("Wages")
                credit_id = get_account_id("Cash") if method=="cash" else get_account_id("Bank")
            elif voucher_type == "Journal":
                accs = list_accounts()
                labels = [f"{a[1]} ({a[2]})" for a in accs]
                ids = [a[0] for a in accs]
                d_sel = st.selectbox("Debit account", options=ids, format_func=lambda x: labels[ids.index(x)])
                c_sel = st.selectbox("Credit account", options=ids, format_func=lambda x: labels[ids.index(x)])
                debit_id, credit_id = d_sel, c_sel
            if debit_id and credit_id:
                add_transaction(str(tx_date), description, float(amount), int(debit_id), int(credit_id), location_id, counterparty_id, None if method=="-" else method, ref)
                st.success("Saved.")

with tabs[1]:
    st.subheader("Weekly P&L")
    today = date.today()
    start = st.date_input("From", value=today - timedelta(days=28))
    end = st.date_input("To", value=today)
    locs = list_locations()
    loc_map = {"All": None}
    for lid,lname in locs: loc_map[lname] = lid
    loc_choice = st.selectbox("Location", list(loc_map.keys()))
    data = pl_by_week(str(start), str(end), loc_map[loc_choice])
    if data:
        loc_lookup = {lid: lname for lid, lname in locs}
        rows = []
        for y,w,lid,revenue,expense,profit in data:
            rows.append({"Year": y,"ISO Week": w,"Location": loc_lookup.get(lid, "(none)"),"Revenue": round(revenue,2),"Expenses": round(expense,2),"Profit": round(profit,2)})
        df = pd.DataFrame(rows)
        st.dataframe(df, use_container_width=True)
        st.write(f"**Total Profit:** {round(df['Profit'].sum(),2)}")
        html = df.to_html(index=False)
        html_full = f"<html><body><h1>Weekly P&L</h1><p>From {start} to {end} — Location: {loc_choice}</p>{html}<p>Total Profit: {round(df['Profit'].sum(),2)}</p></body></html>"
        st.download_button("Download print-friendly report (HTML)", data=html_full, file_name="weekly_pl.html", mime="text/html")
    else:
        st.info("No data yet.")

with tabs[2]:
    st.subheader("Accounts Payable by Supplier")
    ap = ap_balances()
    if ap:
        df = pd.DataFrame(ap, columns=["Supplier","CounterpartyID","Balance"])
        df = df[df["Balance"] != 0].sort_values("Balance", ascending=False)
        st.dataframe(df[["Supplier","Balance"]], use_container_width=True)
    else:
        st.info("No AP yet.")

with tabs[3]:
    st.subheader("Sales by Method")
    today = date.today()
    start = st.date_input("From ", value=today - timedelta(days=28), key="sbm_from3")
    end = st.date_input("To  ", value=today, key="sbm_to3")
    rows = sales_by_method(str(start), str(end))
    if rows:
        df = pd.DataFrame(rows, columns=["Method","Total"])
        st.dataframe(df, use_container_width=True)
    else:
        st.info("No sales yet.")

with tabs[4]:
    st.subheader("Recent Transactions")
    cols, rows = recent_transactions(100)
    if rows:
        st.dataframe(pd.DataFrame(rows, columns=cols), use_container_width=True)
    else:
        st.info("Nothing recorded yet.")

with tabs[5]:
    st.subheader("Settings")
    st.markdown("**Locations**")
    new_loc = st.text_input("Add location", placeholder="e.g., Datchet (new)")
    if st.button("Add Location"):
        if new_loc.strip():
            add_location(new_loc.strip())
            st.success("Location added.")
    st.markdown("---")
    st.markdown("**Suppliers / Counterparties**")
    new_cp = st.text_input("Add counterparty name")
    from db import add_counterparty
    cp_kind = st.selectbox("Type", ["supplier","customer","delivery","other"])
    if st.button("Add Counterparty"):
        if new_cp.strip():
            add_counterparty(new_cp.strip(), cp_kind)
            st.success("Counterparty added.")
    st.markdown("---")
    st.markdown("**Accounts**")
    new_acc = st.text_input("Add account name")
    acc_type = st.selectbox("Account type", ["Asset","Liability","Equity","Income","Expense"])
    if st.button("Add Account"):
        if new_acc.strip():
            add_account(new_acc.strip(), acc_type)
            st.success("Account added.")
