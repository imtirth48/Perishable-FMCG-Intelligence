
from __future__ import annotations

import sys
from pathlib import Path
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

ROOT=Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0,str(ROOT))

from src.database import (
    initialize_database,load_table,replace_table_from_csv,reset_demo_data,
    add_waste_event,create_surplus_action,update_surplus_action,
    add_partner,update_partner_status,update_redistribution
)
from src.analytics import prepare_frames,inventory_enriched,category_metrics,product_health
from src.operations import build_surplus_opportunities,build_impact_summary
from src.exports import dataframe_to_excel

st.set_page_config(page_title="FreshPulse | Retailer Intelligence",page_icon="🥬",layout="wide")

st.markdown("""
<style>
:root {color-scheme:light;}
.block-container {padding-top:1.25rem;padding-bottom:2.2rem;max-width:1650px;}
[data-testid="stAppViewContainer"]{background:#F5F8F6;}
[data-testid="stHeader"]{background:rgba(245,248,246,.94);}
[data-testid="stSidebar"]{background:#FFFFFF;border-right:1px solid #E3EBE6;}
[data-testid="stSidebar"] *{color:#20352A;}
[data-testid="stMetric"]{background:#FFFFFF;border:1px solid #E2EAE5;border-radius:14px;padding:13px 15px;box-shadow:0 2px 8px rgba(20,50,35,.035);}
[data-testid="stMetricLabel"] p{color:#65746B!important;font-size:.8rem;font-weight:650;}
[data-testid="stMetricValue"]{color:#16271F!important;font-weight:800;}
h1,h2,h3,h4{color:#17271F;}
.fp-hero{padding:23px 27px;border-radius:19px;margin-bottom:17px;background:linear-gradient(110deg,#E8F4EE 0%,#F6FAF7 58%,#EEF5F9 100%);border:1px solid #D9E8DF;}
.fp-eyebrow{font-size:.7rem;text-transform:uppercase;letter-spacing:.14em;color:#3A8065;font-weight:800;margin-bottom:7px;}
.fp-title{font-size:1.9rem;line-height:1.13;color:#172D23;font-weight:800;margin:0;}
.fp-subtitle{font-size:.96rem;color:#5D7065;margin-top:8px;max-width:900px;}
.fp-section{font-size:1rem;color:#1D3026;font-weight:780;margin:2px 0;}
.fp-note{font-size:.82rem;color:#75847B;margin-bottom:8px;}
.fp-kpis{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:10px;margin:13px 0;}
.fp-kpi{min-width:0;background:white;border:1px solid #E2EAE5;border-radius:14px;padding:13px 14px;box-shadow:0 2px 8px rgba(20,50,35,.03);}
.fp-label{font-size:.74rem;font-weight:650;color:#68776E;line-height:1.2;margin-bottom:7px;}
.fp-value{font-size:clamp(1.15rem,1.6vw,1.62rem);font-weight:850;letter-spacing:-.035em;color:#172D23;line-height:1.12;white-space:nowrap;}
.fp-small{font-size:.72rem;color:#8A968F;margin-top:6px;}
.fp-status{display:inline-block;padding:4px 9px;border-radius:20px;font-size:.72rem;font-weight:750;}
.fp-green{background:#E6F3EC;color:#27694D;}
.fp-amber{background:#FFF3DC;color:#98631A;}
.fp-red{background:#FCE8E7;color:#A33D3D;}
div[data-testid="stPlotlyChart"]{background:#FFFFFF;border:1px solid #E6ECE8;border-radius:14px;padding:5px;}
.stButton button,div[data-testid="stDownloadButton"] button{border-radius:9px;font-weight:650;}
@media(max-width:1000px){.fp-kpis{grid-template-columns:repeat(3,minmax(0,1fr));}}
@media(max-width:600px){.fp-kpis{grid-template-columns:repeat(2,minmax(0,1fr));gap:7px}.fp-kpi{padding:10px}.fp-value{font-size:1.15rem;}}
</style>
""",unsafe_allow_html=True)

@st.cache_resource
def init_db():
    initialize_database()

@st.cache_data(ttl=8)
def fetch_frames():
    return prepare_frames()

def refresh():
    st.cache_data.clear()
    st.rerun()

init_db()
frames=fetch_frames()
products=frames["products"]
raw_inventory=frames["inventory"]
raw_sales=frames["sales"]
journeys=frames["purchase_journey"]
feedback=frames["consumer_feedback"]

if products.empty:
    st.error("Product table is empty. Upload products in Data Management.")
    st.stop()

def hero(title,subtitle):
    st.markdown(
        f'<div class="fp-hero"><div class="fp-eyebrow">FRESHPULSE · RETAILER EDITION</div>'
        f'<div class="fp-title">{title}</div><div class="fp-subtitle">{subtitle}</div></div>',
        unsafe_allow_html=True
    )

def section(title,subtitle=""):
    st.markdown(f'<div class="fp-section">{title}</div><div class="fp-note">{subtitle}</div>',unsafe_allow_html=True)

def no_data(message):
    st.info(message)

def chart_config():
    return {"displayModeBar":"hover","displaylogo":False,"responsive":True,
            "modeBarButtonsToRemove":["lasso2d","select2d","autoScale2d"]}

def chart_layout(fig,height=320):
    fig.update_layout(template="plotly_white",height=height,
        margin=dict(l=12,r=12,t=17,b=12),
        font=dict(family="Arial",size=11,color="#34483D"),
        paper_bgcolor="rgba(0,0,0,0)",plot_bgcolor="rgba(0,0,0,0)",
        legend_title_text="")
    return fig

def chart_download(frame,name):
    st.download_button(
        "↓ Download chart data (.xlsx)",
        data=dataframe_to_excel(frame,name[:31]),
        file_name=name.lower().replace(" ","_")+".xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        key="xlsx_"+name.replace(" ","_").replace("/","_")
    )

def add_chart(fig,frame,name,height=None):
    st.plotly_chart(fig,use_container_width=True,config=chart_config())
    chart_download(frame,name)

def get_scoped_data(category):
    p=products.copy()
    if category!="All categories":
        p=p[p["category"]==category]
    ids=set(p["product_id"])
    s=raw_sales[raw_sales["product_id"].isin(ids)].copy()
    i=raw_inventory[raw_inventory["product_id"].isin(ids)].copy()
    f=feedback[feedback["product_id"].isin(ids)].copy()
    j=journeys[journeys["intended_product_id"].isin(ids)].copy()
    return p,s,i,f,j

def category_chart(p,s,i):
    cat=category_metrics(p,s,i)
    fig=px.bar(cat.sort_values("revenue"),x="revenue",y="category",orientation="h",
        text="revenue",color="revenue",color_continuous_scale=["#CDE8DB","#218363"],
        labels={"revenue":"Sales value (₹)","category":"FMCG category"})
    fig.update_traces(texttemplate="₹%{x:,.0f}",textposition="outside",cliponaxis=False)
    fig.update_layout(coloraxis_showscale=False,xaxis_title="Sales value (₹)",yaxis_title="")
    return chart_layout(fig,320),cat

def sales_trend_chart(s):
    if s.empty: return None,pd.DataFrame()
    x=s.copy()
    x["revenue"]=x["quantity"]*x["unit_price"]
    trend=x.groupby("sale_date",as_index=False)["revenue"].sum().sort_values("sale_date")
    fig=px.area(trend,x="sale_date",y="revenue",labels={"sale_date":"Date","revenue":"Sales value (₹)"})
    fig.update_traces(line_color="#287F65",fillcolor="rgba(40,127,101,.12)")
    fig.update_layout(xaxis_title="",yaxis_title="Sales value (₹)")
    return chart_layout(fig,320),trend

def sankey_chart(j,product_frame,height=350):
    if j.empty:return None,pd.DataFrame()
    lookup=product_frame.set_index("product_id")["product_name"].to_dict()
    x=j.copy()
    x["intended_name"]=x["intended_product_id"].map(lookup).fillna(x["intended_product_id"])
    x["purchased_name"]=x["purchased_product_id"].map(lookup).fillna(x["purchased_product_id"])
    flow=x.groupby(["intended_name","purchased_name"],as_index=False).size().rename(columns={"size":"journeys"})
    flow=flow.sort_values("journeys",ascending=False).head(40)
    labels=list(dict.fromkeys(["Intended · "+n for n in flow["intended_name"]]+["Purchased · "+n for n in flow["purchased_name"]]))
    ix={label:i for i,label in enumerate(labels)}
    fig=go.Figure(data=[go.Sankey(
        arrangement="snap",
        node=dict(pad=14,thickness=16,label=labels,color=["#3C9274" if x.startswith("Intended") else "#8BBBA6" for x in labels]),
        link=dict(source=[ix["Intended · "+n] for n in flow["intended_name"]],
                  target=[ix["Purchased · "+n] for n in flow["purchased_name"]],
                  value=flow["journeys"].tolist(),color="rgba(65,139,108,.22)")
    )])
    return chart_layout(fig,height),flow

def inventory_bucket_data(i,p):
    x=inventory_enriched(i,p)
    if x.empty:return None,x
    x["remaining_bucket"]=x["days_remaining"].apply(
        lambda d:"Expired" if d<0 else ("0–2 days" if d<=2 else ("3–5 days" if d<=5 else "6+ days"))
    )
    grouped=x.groupby(["product_name","remaining_bucket"],as_index=False)["batch_qty"].sum()
    order=["Expired","0–2 days","3–5 days","6+ days"]
    fig=px.bar(grouped,x="product_name",y="batch_qty",color="remaining_bucket",barmode="stack",
        category_orders={"remaining_bucket":order},
        color_discrete_map={"Expired":"#C94C4C","0–2 days":"#E58B4A","3–5 days":"#E5BD58","6+ days":"#3C9876"},
        labels={"product_name":"Product","batch_qty":"Inventory units","remaining_bucket":"Remaining shelf life"})
    fig.update_layout(xaxis_title="",yaxis_title="Units on shelf")
    return chart_layout(fig,320),grouped

def sentiment_chart(f,p):
    if f.empty:return None,pd.DataFrame()
    x=f.merge(p[["product_id","product_name"]],on="product_id",how="left")
    grouped=x.groupby(["aspect","sentiment"],as_index=False).size().rename(columns={"size":"responses"})
    fig=px.bar(grouped,x="aspect",y="responses",color="sentiment",barmode="group",
        color_discrete_map={"Positive":"#318767","Neutral":"#D7A441","Negative":"#C95757"},
        labels={"aspect":"Consumer aspect","responses":"Responses"})
    fig.update_layout(xaxis_title="",yaxis_title="Number of responses")
    return chart_layout(fig,320),grouped

def health_chart(p,s,i,f):
    health=product_health(p,s,i,f)
    fig=px.bar(health.sort_values("health_score"),x="health_score",y="product_name",orientation="h",
        color="health_status",text="health_score",range_x=[0,100],
        color_discrete_map={"Healthy":"#318767","Watch":"#D7A441","At risk":"#C95757"},
        labels={"health_score":"Health index / 100","product_name":"Product"})
    fig.update_traces(texttemplate="%{text:.0f}",textposition="outside",cliponaxis=False)
    fig.update_layout(xaxis_title="Health score / 100",yaxis_title="")
    return chart_layout(fig,320),health

def status_pill(value):
    cls="fp-green" if value in {"Healthy","Delivered","Completed","Picked up"} else (
        "fp-red" if value in {"At risk","Expired","Rejected"} else "fp-amber"
    )
    return f'<span class="fp-status {cls}">{value}</span>'

with st.sidebar:
    st.markdown("## 🥬 FreshPulse")
    st.caption("RETAILER INTELLIGENCE & WASTE RESCUE")
    page=st.radio("WORKSPACE",[
        "Executive Dashboard","Inventory & Expiry","Waste & Surplus",
        "NGO & Redistribution","Sales & Category","Product Health",
        "Consumer Intelligence","Reports & Impact","Data Management"
    ],label_visibility="collapsed")
    st.divider()
    options=["All categories"]+sorted(products["category"].dropna().unique().tolist())
    category=st.selectbox("Category filter",options)
    st.divider()
    st.caption("Local SQLite database")
    st.caption("Demo data is synthetic")
    st.caption("Python · Streamlit · SQLite · Plotly")

product_scope,sales_scope,inventory_scope,feedback_scope,journey_scope=get_scoped_data(category)
inventory_view=inventory_enriched(inventory_scope,product_scope)
sales_value=float((sales_scope["quantity"]*sales_scope["unit_price"]).sum()) if not sales_scope.empty else 0
units_sold=int(sales_scope["quantity"].sum()) if not sales_scope.empty else 0
stock_units=int(inventory_scope["batch_qty"].sum()) if not inventory_scope.empty else 0
expiry_units=int(inventory_view.loc[inventory_view["days_remaining"]<=2,"batch_qty"].sum()) if not inventory_view.empty else 0
avg_rating=float(feedback_scope["rating"].mean()) if not feedback_scope.empty else 0
waste=load_table("waste_events")
actions=load_table("surplus_actions")
partners=load_table("redistribution_partners")
transactions=load_table("redistribution_transactions")
scope_ids=set(product_scope["product_id"])
waste_scope=waste[waste["product_id"].isin(scope_ids)].copy() if not waste.empty else waste.copy()
actions_scope=actions[actions["product_id"].isin(scope_ids)].copy() if not actions.empty else actions.copy()
transactions_scope=transactions[transactions["product_id"].isin(scope_ids)].copy() if not transactions.empty else transactions.copy()
impact=build_impact_summary(waste_scope,actions_scope,transactions_scope)

def kpi_strip():
    vals=[
        ("Sales value",f"₹{sales_value:,.0f}"),
        ("Inventory on hand",f"{stock_units:,} units"),
        ("Expiry-risk stock",f"{expiry_units:,} units"),
        ("Actual waste",f"{impact['waste_units']:,} units"),
        ("Recovered via donation",f"{impact['donated_units']:,} units")
    ]
    html='<div class="fp-kpis">'
    for label,value in vals:
        html+=f'<div class="fp-kpi"><div class="fp-label">{label}</div><div class="fp-value">{value}</div></div>'
    html+='</div>'
    st.markdown(html,unsafe_allow_html=True)

# --- Executive Dashboard: six core charts + retailer action indicators ---
if page=="Executive Dashboard":
    hero("Good morning. Here's your fresh-stock picture.","See what is selling, what is nearing expiry, what shoppers switch to, and where action may be needed.")
    kpi_strip()
    st.caption("Prototype mode: the bundled sales, inventory, shopper journeys, feedback and events are synthetic examples.")
    a,b=st.columns(2,gap="large")
    with a:
        section("01 · Category sales performance","Which category contributes the most sales value?")
        fig,cat=category_chart(product_scope,sales_scope,inventory_scope)
        add_chart(fig,cat,"Category sales performance")
    with b:
        section("02 · Waste exposure by category","Recorded waste cost from waste events.")
        w=waste_scope.merge(products[["product_id","category","product_name"]],on="product_id",how="left")
        waste_cat=w.groupby("category",as_index=False).agg(waste_cost=("waste_cost","sum"),waste_units=("quantity","sum")) if not w.empty else pd.DataFrame(columns=["category","waste_cost","waste_units"])
        if not waste_cat.empty:
            fig=px.bar(waste_cat.sort_values("waste_cost"),x="waste_cost",y="category",orientation="h",text="waste_cost",
                       color="waste_cost",color_continuous_scale=["#F4D9D4","#C75B50"],labels={"waste_cost":"Recorded waste cost (₹)","category":"Category"})
            fig.update_traces(texttemplate="₹%{x:,.0f}",textposition="outside")
            fig.update_layout(coloraxis_showscale=False,xaxis_title="Recorded waste cost (₹)",yaxis_title="")
            add_chart(chart_layout(fig,320),waste_cat,"Waste exposure by category")
        else:no_data("No waste events recorded.")
    a,b=st.columns(2,gap="large")
    with a:
        section("03 · Consumer purchase switching","Intended product → product actually purchased.")
        fig,flow=sankey_chart(journey_scope,products,350)
        if fig is not None:add_chart(fig,flow,"Consumer purchase journey")
        else:no_data("No purchase-journey data.")
    with b:
        section("04 · Inventory by remaining shelf life","Quantity on hand split into expired, critical, watch and fresh stock.")
        fig,inv_buckets=inventory_bucket_data(inventory_scope,product_scope)
        if fig is not None:add_chart(fig,inv_buckets,"Inventory shelf life")
        else:no_data("No inventory records.")
    a,b=st.columns(2,gap="large")
    with a:
        section("05 · Product health index","Freshness + demand momentum + consumer rating.")
        fig,health=health_chart(product_scope,sales_scope,inventory_scope,feedback_scope)
        add_chart(fig,health[["product_name","category","freshness_score","demand_score","sentiment_score","health_score","health_status"]],"Product health index")
    with b:
        section("06 · Consumer voice by aspect","What consumers say about freshness, taste, price, packaging and availability.")
        fig,sent=sentiment_chart(feedback_scope,product_scope)
        if fig is not None:add_chart(fig,sent,"Consumer sentiment by aspect")
        else:no_data("No consumer feedback records.")
    st.divider()
    section("Today's retailer action queue","Rule-based suggestions from current batch stock and recent sales; confirm before acting.")
    opportunities=build_surplus_opportunities(product_scope,inventory_scope,sales_scope)
    if category!="All categories" and not opportunities.empty: opportunities=opportunities[opportunities["category"]==category]
    if opportunities.empty:
        st.success("No current expiry-window opportunities found in this demo selection.")
    else:
        st.dataframe(opportunities[["batch_id","product_name","store_id","batch_qty","days_remaining","avg_daily_demand","estimated_surplus_units","estimated_surplus_cost"]].head(10),
                     use_container_width=True,hide_index=True)
        st.caption("Estimated surplus is a simple FEFO allocation heuristic, not a validated forecast or confirmed waste.")

# --- Inventory & Expiry ---
elif page=="Inventory & Expiry":
    hero("Inventory & shelf-life control","Monitor stock by batch, store and expiry date. Use FEFO: First Expired, First Out.")
    inv=inventory_view.copy()
    if inv.empty:no_data("No inventory rows.")
    else:
        c=st.columns(4)
        c[0].metric("Batches",f"{len(inv):,}")
        c[1].metric("Units on hand",f"{inv['batch_qty'].sum():,}")
        c[2].metric("Expired units",f"{inv.loc[inv['days_remaining']<0,'batch_qty'].sum():,}")
        c[3].metric("Due in 0–2 days",f"{inv.loc[inv['days_remaining'].between(0,2),'batch_qty'].sum():,}")
        inv["batch_label"]=inv["product_name"]+" · "+inv["batch_id"]+" · "+inv["store_id"]
        show=inv.sort_values(["expiry_date","batch_qty"],ascending=[True,False]).head(45)
        fig=px.timeline(show,x_start="received_date",x_end="expiry_date",y="batch_label",color="expiry_status",
            hover_data=["batch_qty","days_remaining","lifecycle_pct_remaining"],
            color_discrete_map={"Expired":"#C94C4C","Critical · 0–2 days":"#E58B4A","Watch · 3–5 days":"#E5BD58","Fresh · 6+ days":"#3C9876"})
        fig.update_yaxes(autorange="reversed",title="")
        fig.update_xaxes(title="Received date → expiry date")
        add_chart(chart_layout(fig,max(440,min(850,25*len(show)))),show[["batch_id","product_name","category","store_id","batch_qty","received_date","expiry_date","days_remaining","expiry_status"]],"Inventory lifecycle")
        st.markdown("#### FEFO shelf register")
        st.dataframe(inv.sort_values(["expiry_date","store_id"])[["batch_id","product_name","category","store_id","batch_qty","received_date","expiry_date","days_remaining","expiry_status"]],
                     use_container_width=True,hide_index=True)
        chart_download(inv,"Inventory batch register")

# --- Waste & Surplus ---
elif page=="Waste & Surplus":
    hero("Waste & surplus rescue","Turn expiry warnings into traceable retailer decisions: markdown, transfer, donate or record actual waste.")
    ops=build_surplus_opportunities(product_scope,inventory_scope,sales_scope)
    if category!="All categories" and not ops.empty:ops=ops[ops["category"]==category]
    a,b,c,d=st.columns(4)
    a.metric("At-risk batches",int((inventory_view["days_remaining"]<=3).sum()) if not inventory_view.empty else 0)
    b.metric("Potential surplus units",int(ops["estimated_surplus_units"].sum()) if not ops.empty else 0)
    c.metric("Recorded waste units",impact["waste_units"])
    d.metric("Recorded waste cost",f"₹{impact['waste_cost']:,.0f}")
    st.caption("Potential surplus is an estimate. Actual waste is counted only after a waste event is recorded.")
    section("Surplus opportunity queue","Batches nearing expiry, compared with recent average daily demand.")
    if not ops.empty:
        add_ops=ops[ops["estimated_surplus_units"]>0]
        st.dataframe(add_ops[["batch_id","product_name","category","store_id","batch_qty","days_remaining","avg_daily_demand","projected_demand_before_expiry","estimated_surplus_units","estimated_surplus_cost"]],
                     use_container_width=True,hide_index=True)
        chart_download(add_ops,"Surplus opportunity queue")
    else:no_data("No surplus opportunity in the selected category right now.")
    st.divider()
    left,right=st.columns(2,gap="large")
    with left:
        section("Create a surplus action","Record a planned markdown, inter-store transfer or donation.")
        available_batches=inventory_view[inventory_view["batch_qty"]>0].copy()
        if available_batches.empty:
            no_data("No stock batches are available for a surplus action.")
        else:
            label_map={r["batch_id"]:f'{r["product_name"]} · {r["store_id"]} · {int(r["batch_qty"])} units · {int(r["days_remaining"])} days left' for _,r in available_batches.iterrows()}
            with st.form("create_surplus_action"):
                selected_batch=st.selectbox("Stock batch",list(label_map),format_func=lambda x:label_map[x])
                selected_action=st.selectbox("Action type",["Markdown","Transfer","Donation"])
                batch_qty=int(available_batches.loc[available_batches["batch_id"]==selected_batch,"batch_qty"].iloc[0])
                qty=st.number_input("Quantity to allocate",min_value=1,max_value=max(1,batch_qty),value=min(5,max(1,batch_qty)),step=1)
                discount=st.slider("Markdown discount (%)",0,70,20) if selected_action=="Markdown" else 0
                destination=st.text_input("Destination store",placeholder="Required for a transfer") if selected_action=="Transfer" else ""
                active_partners=partners[partners["active"]==1] if not partners.empty else partners
                partner_id=None
                if selected_action=="Donation":
                    if active_partners.empty:
                        st.warning("Add an active partner in NGO & Redistribution before creating a donation.")
                    else:
                        partner_opts={int(r["partner_id"]):r["partner_name"]+" · "+r["location"] for _,r in active_partners.iterrows()}
                        partner_id=st.selectbox("Donation partner",list(partner_opts),format_func=lambda x:partner_opts[x])
                notes=st.text_input("Notes",placeholder="Reason or operational context")
                submit=st.form_submit_button("Create planned action",type="primary",disabled=(selected_action=="Donation" and active_partners.empty))
            if submit:
                try:
                    if selected_action=="Transfer" and not destination.strip():
                        raise ValueError("Enter a destination store.")
                    action_id=create_surplus_action(selected_batch,qty,selected_action,discount,destination,partner_id,notes)
                    st.success(f"Action #{action_id} created. Inventory is unchanged until the action is completed (or donation is delivered).")
                    refresh()
                except Exception as exc:st.error(str(exc))
    with right:
        section("Record actual waste","Only use this for stock that has actually been disposed of or rejected.")
        waste_batches=inventory_view[inventory_view["batch_qty"]>0]
        if waste_batches.empty:no_data("No remaining batches available.")
        else:
            wb_map={r["batch_id"]:f'{r["product_name"]} · {r["store_id"]} · {int(r["batch_qty"])} units' for _,r in waste_batches.iterrows()}
            with st.form("record_waste"):
                wb=st.selectbox("Batch to write off",list(wb_map),format_func=lambda x:wb_map[x])
                wb_qty=int(waste_batches.loc[waste_batches["batch_id"]==wb,"batch_qty"].iloc[0])
                wq=st.number_input("Actual quantity wasted",min_value=1,max_value=max(1,wb_qty),value=1,step=1)
                reason=st.selectbox("Waste reason",["Expired","Quality rejection","Damaged packaging","Temperature excursion","Customer return","Other"])
                notes=st.text_input("Waste notes")
                waste_submit=st.form_submit_button("Record actual waste",type="primary")
            if waste_submit:
                try:
                    add_waste_event(wb,wq,reason,notes=notes)
                    st.success("Waste event recorded and batch stock reduced.")
                    refresh()
                except Exception as exc:st.error(str(exc))
    st.divider()
    section("Recent surplus actions","Complete markdowns and transfers only after the retailer confirms the operation.")
    actions_now=load_table("surplus_actions")
    if actions_now.empty:no_data("No actions recorded.")
    else:
        actions_display=actions_now.merge(products[["product_id","product_name"]],on="product_id",how="left")
        st.dataframe(actions_display[["action_id","created_at","product_name","store_id","action_type","quantity","discount_pct","target_store","status","notes"]],
                     use_container_width=True,hide_index=True)
        non_donation=actions_now[(actions_now["action_type"]!="Donation") & (actions_now["status"]=="Planned")]
        if not non_donation.empty:
            with st.form("update_action"):
                aid=st.selectbox("Select planned markdown / transfer",non_donation["action_id"].tolist())
                new_status=st.selectbox("Set status",["Completed","Cancelled"])
                update=st.form_submit_button("Update action status")
            if update:
                try:
                    update_surplus_action(aid,new_status)
                    st.success("Action status updated. Completed markdown stock is deducted; completed transfer stock is moved to the destination store.")
                    refresh()
                except Exception as exc:st.error(str(exc))
    st.markdown("#### Actual waste event log")
    if waste.empty:no_data("No waste event records.")
    else:
        log=waste_scope.merge(products[["product_id","product_name","category"]],on="product_id",how="left")
        st.dataframe(log.sort_values("event_date",ascending=False),use_container_width=True,hide_index=True)
        chart_download(log,"Waste event log")

# --- NGO / Redistribution ---
elif page=="NGO & Redistribution":
    hero("Redistribution network","Maintain partner capacity and track surplus donations from request through delivery confirmation.")
    tx=transactions_scope
    partners=load_table("redistribution_partners")
    a,b,c=st.columns(3)
    a.metric("Active partners",int((partners["active"]==1).sum()) if not partners.empty else 0)
    b.metric("Open requests",int(tx["status"].isin(["Requested","Scheduled","Picked up"]).sum()) if not tx.empty else 0)
    c.metric("Delivered units",int(tx.loc[tx["status"]=="Delivered","quantity"].sum()) if not tx.empty else 0)
    left,right=st.columns([1,1.25],gap="large")
    with left:
        section("Add a redistribution partner","Only add organizations that have been independently verified.")
        with st.form("add_partner"):
            partner_name=st.text_input("Organization name")
            location=st.text_input("Location / service area")
            contact=st.text_input("Contact person")
            phone=st.text_input("Phone")
            email=st.text_input("Email")
            accepted=st.multiselect("Accepted product categories",sorted(products["category"].unique().tolist()))
            capacity=st.number_input("Indicative capacity (units)",min_value=0,value=50,step=10)
            add=st.form_submit_button("Add partner",type="primary")
        if add:
            try:
                pid=add_partner(partner_name,location,contact,phone,email,",".join(accepted),capacity)
                st.success(f"Partner #{pid} added.")
                refresh()
            except Exception as exc:st.error(str(exc))
    with right:
        section("Partner directory","Capacity is provided for planning and must be confirmed with the partner.")
        if partners.empty:no_data("No partners yet.")
        else:
            disp=partners.copy()
            disp["status"]=disp["active"].map({1:"Active",0:"Inactive"})
            st.dataframe(disp[["partner_name","location","contact_person","phone","accepted_categories","capacity_units","status"]],
                         use_container_width=True,hide_index=True)
            active=partners[partners["active"]==1]
            inactive=partners[partners["active"]==0]
            if not active.empty or not inactive.empty:
                with st.form("partner_status"):
                    pchoices=partners["partner_id"].tolist()
                    pid=st.selectbox("Partner",pchoices,format_func=lambda x:partners.loc[partners["partner_id"]==x,"partner_name"].iloc[0])
                    current=int(partners.loc[partners["partner_id"]==pid,"active"].iloc[0])
                    new_active=st.selectbox("Set partner status",["Active","Inactive"],index=0 if current else 1)
                    save=st.form_submit_button("Save partner status")
                if save:
                    update_partner_status(pid,new_active=="Active")
                    st.success("Partner status updated.")
                    refresh()
    st.divider()
    section("Donation tracking","A donation is counted as recovered only when its status reaches Delivered.")
    if tx.empty:no_data("No donation transactions yet. Create a Donation action from Waste & Surplus.")
    else:
        full=tx.merge(partners[["partner_id","partner_name"]],on="partner_id",how="left").merge(
            products[["product_id","product_name"]],on="product_id",how="left"
        )
        st.dataframe(full[["transaction_id","product_name","partner_name","store_id","quantity","requested_at","scheduled_pickup","status","delivered_at"]],
                     use_container_width=True,hide_index=True)
        updateable=tx[tx["status"]!="Delivered"]
        if not updateable.empty:
            with st.form("update_donation"):
                tid=st.selectbox("Donation transaction",updateable["transaction_id"].tolist())
                txrow=tx[tx["transaction_id"]==tid].iloc[0]
                status=st.selectbox("New status",["Requested","Scheduled","Picked up","Delivered","Rejected"],
                    index=["Requested","Scheduled","Picked up","Delivered","Rejected"].index(txrow["status"]) if txrow["status"] in ["Requested","Scheduled","Picked up","Delivered","Rejected"] else 0)
                pickup=st.date_input("Scheduled pickup date")
                note=st.text_input("Handover / status notes")
                save_tx=st.form_submit_button("Update donation status",type="primary")
            if save_tx:
                try:
                    update_redistribution(tid,status,pickup if status=="Scheduled" else None,note or None)
                    st.success("Donation status updated. Inventory is deducted only when status becomes Delivered.")
                    refresh()
                except Exception as exc:st.error(str(exc))

# --- Sales and category ---
elif page=="Sales & Category":
    hero("Sales & category intelligence","Understand category contribution, demand movement and shopper substitution.")
    kpi1,kpi2,kpi3,kpi4=st.columns(4)
    kpi1.metric("Units sold",f"{units_sold:,}")
    kpi2.metric("Sales value",f"₹{sales_value:,.0f}")
    kpi3.metric("Categories",products["category"].nunique())
    kpi4.metric("Shopper switch rate",f"{(journey_scope['intended_product_id']!=journey_scope['purchased_product_id']).mean()*100:.1f}%" if not journey_scope.empty else "N/A")
    fig,cat=category_chart(product_scope,sales_scope,inventory_scope)
    section("Sales value by category")
    add_chart(fig,cat,"Sales and category")
    fig,trend=sales_trend_chart(sales_scope)
    if fig is not None:
        section("Daily sales trend")
        add_chart(fig,trend,"Daily sales trend")
    fig,flow=sankey_chart(journey_scope,products,470)
    if fig is not None:
        section("Consumer purchase switching")
        add_chart(fig,flow,"Consumer product switching")
    st.markdown("#### Product performance table")
    if not sales_scope.empty:
        s=sales_scope.copy()
        s["sales_value"]=s["quantity"]*s["unit_price"]
        per=s.groupby("product_id",as_index=False).agg(units_sold=("quantity","sum"),sales_value=("sales_value","sum"))
        per=per.merge(products[["product_id","product_name","category"]],on="product_id",how="left")
        st.dataframe(per[["product_name","category","units_sold","sales_value"]].sort_values("sales_value",ascending=False),
                     use_container_width=True,hide_index=True)
        chart_download(per,"Product performance")

# --- Consumer Intelligence ---
elif page=="Consumer Intelligence":
    hero("Consumer intelligence","Explore consumer perception of freshness, taste, price, packaging and availability.")
    if feedback_scope.empty:no_data("No consumer feedback records.")
    else:
        a,b,c=st.columns(3)
        a.metric("Feedback records",len(feedback_scope))
        b.metric("Average rating",f"{feedback_scope['rating'].mean():.2f}/5")
        c.metric("Negative feedback",f"{(feedback_scope['sentiment']=='Negative').mean():.1%}")
        sent=feedback_scope.groupby("sentiment",as_index=False).size().rename(columns={"size":"responses"})
        fig=px.pie(sent,names="sentiment",values="responses",hole=.58,color="sentiment",
            color_discrete_map={"Positive":"#318767","Neutral":"#D7A441","Negative":"#C95757"})
        fig.update_layout(template="plotly_white",height=340,paper_bgcolor="rgba(0,0,0,0)")
        section("Overall sentiment distribution")
        add_chart(fig,sent,"Overall consumer sentiment")
        asp=feedback_scope.groupby(["aspect","sentiment"],as_index=False).size().rename(columns={"size":"responses"})
        fig=px.bar(asp,x="aspect",y="responses",color="sentiment",barmode="group",
            color_discrete_map={"Positive":"#318767","Neutral":"#D7A441","Negative":"#C95757"})
        fig.update_layout(template="plotly_white",height=350,xaxis_title="",yaxis_title="Responses",paper_bgcolor="rgba(0,0,0,0)")
        section("Sentiment by product attribute")
        add_chart(fig,asp,"Sentiment by aspect")
        detail=feedback_scope.merge(products[["product_id","product_name"]],on="product_id",how="left")
        st.markdown("#### Consumer feedback records")
        st.dataframe(detail[["feedback_date","product_name","rating","sentiment","aspect","comment"]].sort_values("feedback_date",ascending=False),
                     use_container_width=True,hide_index=True)
        chart_download(detail,"Consumer feedback")

# --- Product Health ---
elif page=="Product Health":
    hero("Product health index","Prioritize products for investigation using freshness, demand movement and consumer rating signals.")
    health=product_health(product_scope,sales_scope,inventory_scope,feedback_scope)
    a,b,c=st.columns(3)
    a.metric("Average product health",f"{health['health_score'].mean():.1f}/100" if not health.empty else "N/A")
    b.metric("Products at risk",int((health["health_status"]=="At risk").sum()) if not health.empty else 0)
    c.metric("Products monitored",len(health))
    section("Product health comparison","The index is exploratory and is not a food-safety or product-quality certification.")
    fig=px.bar(health.sort_values("health_score"),x="health_score",y="product_name",orientation="h",
        color="health_status",text="health_score",range_x=[0,100],
        color_discrete_map={"Healthy":"#318767","Watch":"#D7A441","At risk":"#C95757"},
        labels={"health_score":"Health index / 100","product_name":"Product"})
    fig.update_traces(texttemplate="%{text:.0f}",textposition="outside",cliponaxis=False)
    fig.update_layout(template="plotly_white",height=430,paper_bgcolor="rgba(0,0,0,0)",plot_bgcolor="rgba(0,0,0,0)",xaxis_title="Health score / 100",yaxis_title="")
    add_chart(fig,health,"Product health index")
    view=health[["product_name","category","freshness_score","demand_score","sentiment_score","health_score","health_status","stock_units","expiry_risk_units"]].copy()
    view.columns=["Product","Category","Freshness / 100","Demand momentum / 100","Consumer rating / 100","Health / 100","Status","Stock units","Expiry-risk units"]
    st.markdown("#### Score components")
    st.dataframe(view.round(1),use_container_width=True,hide_index=True)
    chart_download(view,"Product health components")
    with st.expander("How the index is calculated"):
        st.markdown("""
        - Freshness proxy: 40%, weighted by inventory quantity and remaining shelf life.
        - Demand momentum: 35%, normalized recent 7-day sales movement versus the preceding 7 days.
        - Consumer rating: 25%, average rating converted to a 0–100 scale.
        - Combined health index = freshness × 0.40 + demand momentum × 0.35 + consumer rating × 0.25.

        This is an explainable prototype metric. The weights and thresholds need validation with a retailer's operations and quality teams before operational use.
        """)

# --- Reports & impact ---
elif page=="Reports & Impact":
    hero("Waste, recovery & impact report","Separate actual disposal, completed commercial recovery and delivered donations.")
    waste=waste_scope
    actions=actions_scope
    tx=transactions_scope
    impact=build_impact_summary(waste,actions,tx)
    a,b,c,d=st.columns(4)
    a.metric("Actual waste",f"{impact['waste_units']:,} units")
    b.metric("Recorded waste cost",f"₹{impact['waste_cost']:,.0f}")
    c.metric("Markdown units sold",f"{impact['markdown_units']:,}")
    d.metric("Donated & delivered",f"{impact['donated_units']:,} units")
    e,f=st.columns(2)
    with e:
        section("Actual waste by reason","Based on user-recorded waste events.")
        if not waste.empty:
            wr=waste.groupby("reason",as_index=False).agg(quantity=("quantity","sum"),waste_cost=("waste_cost","sum"))
            fig=px.bar(wr.sort_values("waste_cost"),x="waste_cost",y="reason",orientation="h",text="waste_cost",
                color="waste_cost",color_continuous_scale=["#F4D9D4","#C75B50"])
            fig.update_layout(template="plotly_white",height=320,coloraxis_showscale=False,paper_bgcolor="rgba(0,0,0,0)")
            add_chart(fig,wr,"Waste by reason")
        else:no_data("No actual waste recorded.")
    with f:
        section("Completed recovery mix","Completed markdowns, transfers and delivered donations.")
        mix=pd.DataFrame([
            {"recovery_type":"Markdown sold","units":impact["markdown_units"]},
            {"recovery_type":"Transfer completed","units":impact["transfer_units"]},
            {"recovery_type":"Donation delivered","units":impact["donated_units"]},
        ])
        fig=px.bar(mix,x="recovery_type",y="units",text_auto=True,color="recovery_type",
                   color_discrete_sequence=["#318767","#5D91B5","#D7A441"])
        fig.update_layout(template="plotly_white",height=320,showlegend=False,xaxis_title="",paper_bgcolor="rgba(0,0,0,0)")
        add_chart(fig,mix,"Completed recovery mix")
    st.info("This prototype reports actual waste events and completed actions separately. It does not yet calculate a verified 'waste avoided' or CO₂e impact figure because a valid baseline and documented emission factors are not configured.")
    st.markdown("#### Monthly recorded waste")
    if not waste.empty:
        w=waste.copy()
        w["month"]=pd.to_datetime(w["event_date"]).dt.to_period("M").astype(str)
        monthly=w.groupby("month",as_index=False).agg(waste_units=("quantity","sum"),waste_cost=("waste_cost","sum"))
        fig=px.line(monthly,x="month",y="waste_cost",markers=True)
        fig.update_layout(template="plotly_white",height=300,paper_bgcolor="rgba(0,0,0,0)")
        add_chart(fig,monthly,"Monthly waste report")
        chart_download(w,"Waste events detail")

# --- Data Management ---
elif page=="Data Management":
    hero("Data management","Manage the local SQLite database and load approved data when you are ready.")
    st.warning("Bundled records are synthetic. Use public, licensed, anonymized or approved data only. Do not upload employer-confidential or personal customer data.")
    table=st.selectbox("Table to replace",list(__import__("src.database",fromlist=["TABLE_COLUMNS"]).TABLE_COLUMNS.keys()))
    upload=st.file_uploader(f"Upload {table}.csv",type=["csv"])
    if upload and st.button("Validate and replace table",type="primary"):
        try:
            count=replace_table_from_csv(table,upload)
            st.success(f"Replaced {table} with {count:,} records.")
            refresh()
        except Exception as exc:st.error(f"Upload not applied: {exc}")
    counts=[{"Table":name,"Rows":len(load_table(name))} for name in __import__("src.database",fromlist=["TABLE_COLUMNS"]).TABLE_COLUMNS]
    st.markdown("#### SQLite table counts")
    st.dataframe(pd.DataFrame(counts),use_container_width=True,hide_index=True)
    st.markdown("#### CSV templates")
    st.caption("Download the exact column structure before importing your own approved records.")
    template_names = list(__import__("src.database",fromlist=["TABLE_COLUMNS"]).TABLE_COLUMNS)
    template_cols = st.columns(3)
    for idx,name in enumerate(template_names):
        template_path = ROOT / "data" / "templates" / f"{name}.csv"
        if template_path.exists():
            template_cols[idx%3].download_button(
                f"Template · {name}",template_path.read_bytes(),f"{name}_template.csv",
                "text/csv",key="template_"+name
            )
    st.markdown("#### Database backups")
    cols=st.columns(3)
    for idx,name in enumerate(__import__("src.database",fromlist=["TABLE_COLUMNS"]).TABLE_COLUMNS):
        cols[idx%3].download_button(f"Export {name}",load_table(name).to_csv(index=False).encode("utf-8"),
                                    f"{name}.csv","text/csv",key="export_"+name)
    st.divider()
    if st.button("Restore all synthetic demo data"):
        reset_demo_data()
        st.success("Demo records restored.")
        refresh()

st.divider()
st.caption("FRESHPULSE · Retailer Edition · Local SQLite prototype · Synthetic demonstration records.")
