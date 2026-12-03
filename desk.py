"""Sophy Quant research workstation. No live order placement."""
import io
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots
from simulate import load_bars, replay
from ai_observer import observe, train_model
from wallet import wallet_at

st.set_page_config(page_title='Sophy Quant | Trading Desk', page_icon='◈', layout='wide', initial_sidebar_state='expanded')
st.markdown('''<style>
.stApp{background:#0b111c;color:#dbe6f4}section[data-testid="stSidebar"]{background:#101a29}
[data-testid="stMetric"]{background:#121f30;border:1px solid #253449;border-radius:8px;padding:12px}
.stTabs [data-baseweb="tab"]{font-weight:600}div[data-testid="stDataFrame"]{border:1px solid #253449}
</style>''',unsafe_allow_html=True)
st.markdown('### ◈ SOPHY QUANT  /  INSTITUTIONAL-STYLE RESEARCH DESK')
mode=st.sidebar.segmented_control('OPERATING MODE',['REPLAY','LIVE MONITOR'],default='REPLAY')
st.sidebar.caption('Live execution is permanently disabled in this build.')
if mode=='LIVE MONITOR':
    st.error('LIVE MONITOR NOT CONNECTED. No live prices, order-book feed, broker connection, or execution available.')
    st.info('This terminal will require authenticated Upstox market feeds and separate exchange-compliant execution infrastructure. Replay mode is operational with CSV data.')
    st.stop()
source=st.sidebar.radio('DATA SOURCE',['Synthetic demo','Historical CSV'])
file=st.sidebar.file_uploader('Historical 3-minute OHLCV',type='csv')
name=st.sidebar.selectbox('MARKET',['SENSEX','NIFTY'])
strategy=st.sidebar.selectbox('SIGNAL POLICY',['Rules-only','AI-filtered'])
cost=st.sidebar.number_input('Assumed round-trip cost (index points)',min_value=0.0,value=0.0,step=0.5)
speed=st.sidebar.select_slider('Replay speed (candles/sec)',options=[1,2,5,10,20,50],value=5)
window=st.sidebar.slider('Chart window',50,300,150,25)
st.sidebar.divider()
st.sidebar.markdown('### ◈ SIMULATION WALLET')
if 'wallet_deposited' not in st.session_state:
    st.session_state.wallet_deposited=0.0
if st.sidebar.button('＋ ₹1,000 ADD FUNDS',use_container_width=True):
    st.session_state.wallet_deposited+=1000.0
if st.sidebar.button('↺ RESET WALLET',use_container_width=True):
    st.session_state.wallet_deposited=0.0
st.sidebar.metric('Virtual deposits',f'₹{st.session_state.wallet_deposited:,.2f}')
st.sidebar.caption('Simulation only. ₹1,000 is a virtual top-up, not a broker transfer.')
st.sidebar.divider()
st.sidebar.error('EXECUTION LOCKED · NO LIVE ORDERS')
st.sidebar.caption('Paper results use index points, NOT option premiums or rupee P&L.')
if file is None and source=='Historical CSV':
    st.info('Upload a SENSEX or NIFTY three-minute candle CSV to initialize the desk. Columns: time, open, high, low, close, volume (optional).')
    st.stop()
if source=='Synthetic demo':
    from demo_data import generate
    raw=generate(name).to_csv().encode()
    st.warning('SYNTHETIC DEMO — fictional prices; no evidence of trading performance.')
else:
    raw=file.getvalue()
try:
    bars=load_bars(io.BytesIO(raw))
    if len(bars)<300: raise ValueError('Need at least 300 candles')
except Exception as exc:
    st.error(f'Dataset rejected: {exc}');st.stop()
start=max(50,int(len(bars)*.65))
@st.cache_data(show_spinner='Simulating trading decisions...')
def sim(raw,name,ai,cost):
    return replay(load_bars(io.BytesIO(raw)),name,ai=ai,cost_points=cost)
try: trades,report=sim(raw,name,strategy=='AI-filtered',cost)
except Exception as exc:st.error(f'Backtest error: {exc}');st.stop()
ledger=pd.DataFrame(trades)
if not ledger.empty:
    for c in ['entry_time','exit_time','signal_time']:ledger[c]=pd.to_datetime(ledger[c],utc=True)
fingerprint=(hash(raw),name,strategy,cost)
if st.session_state.get('desk_fingerprint')!=fingerprint:
    st.session_state.update(desk_fingerprint=fingerprint,desk_cursor=start,desk_playing=False)
@st.fragment(run_every='1s')
def terminal():
    if st.session_state.desk_playing:
        st.session_state.desk_cursor=min(len(bars)-1,st.session_state.desk_cursor+speed)
        if st.session_state.desk_cursor==len(bars)-1:st.session_state.desk_playing=False
    i=st.session_state.desk_cursor
    a,b,c,d,e=st.columns([1,1,1,1,5])
    with a:
        if st.button('▶ PLAY',use_container_width=True):st.session_state.desk_playing=True;st.rerun(scope='fragment')
    with b:
        if st.button('Ⅱ PAUSE',use_container_width=True):st.session_state.desk_playing=False;st.rerun(scope='fragment')
    with c:
        if st.button('⏭ STEP',use_container_width=True):st.session_state.desk_playing=False;st.session_state.desk_cursor=min(len(bars)-1,i+1);st.rerun(scope='fragment')
    with d:
        if st.button('↺ RESET',use_container_width=True):st.session_state.desk_playing=False;st.session_state.desk_cursor=start;st.rerun(scope='fragment')
    with e:
        v=st.slider('TIMELINE',start,len(bars)-1,i,key='desk_seek')
        if v!=i:st.session_state.desk_cursor=v;st.session_state.desk_playing=False;st.rerun(scope='fragment')
    i=st.session_state.desk_cursor
    visible=bars.iloc[:i+1];now=visible.index[-1]
    past=ledger[ledger.entry_time<=now] if not ledger.empty else ledger
    closed=past[past.exit_time<=now] if not past.empty else past
    active=past[past.exit_time>now] if not past.empty else past
    pnl=float(closed.net_underlying_points.sum()) if not closed.empty else 0.
    wins=int((closed.net_underlying_points>0).sum()) if not closed.empty else 0
    wr=100*wins/len(closed) if len(closed) else 0.
    eq=closed.net_underlying_points.cumsum() if not closed.empty else pd.Series(dtype=float)
    dd=float((eq.cummax().clip(lower=0)-eq).max()) if len(eq) else 0.
    snapshot=wallet_at(trades,now,st.session_state.wallet_deposited)
    st.markdown('#### VIRTUAL WALLET  /  INR PROXY')
    wc=st.columns(5)
    for col,label,value in zip(wc,['DEPOSITED','EQUITY','AVAILABLE','RESERVED','REALIZED PROXY P&L'],[snapshot.deposited,snapshot.equity,snapshot.available,snapshot.reserved,snapshot.realized]):
        col.metric(label,f'₹{value:,.2f}')
    st.caption(f'Accepted proxy trades: {snapshot.executed} | Rejected for insufficient virtual funds: {snapshot.rejected}. Each trade reserves ₹1,000 until exit. Index points are converted at an illustrative ₹1 per point, NOT actual options P&L. Seeking recalculates wallet results.')
    st.caption(f'● {"REPLAY RUNNING" if st.session_state.desk_playing else "REPLAY PAUSED"}  |  {name}  |  {now}  |  BAR {i+1:,} / {len(bars):,}  |  HISTORICAL DATA')
    k=st.columns(6)
    for col,label,value in zip(k,['LAST','CHANGE / BAR','NET POINTS','CLOSED TRADES','WIN RATE','MAX DRAWDOWN'],[f'{visible.close.iloc[-1]:,.2f}',f'{visible.close.iloc[-1]-visible.close.iloc[-2]:+.2f}',f'{pnl:+,.2f}',str(len(closed)),f'{wr:.1f}%',f'{dd:,.2f}']):col.metric(label,value)
    chart=bars.iloc[max(0,i-window+1):i+1]
    left,right=st.columns([3.5,1.3],gap='medium')
    with left:
        st.markdown('#### PRICE ACTION / EXECUTION MAP')
        fig=make_subplots(rows=2,cols=1,shared_xaxes=True,vertical_spacing=.04,row_heights=[.79,.21])
        fig.add_trace(go.Candlestick(x=chart.index,open=chart.open,high=chart.high,low=chart.low,close=chart.close,increasing_line_color='#24b89a',decreasing_line_color='#e65d74',name=name),row=1,col=1)
        if chart.volume.sum()>0:fig.add_trace(go.Bar(x=chart.index,y=chart.volume,marker_color='#607b99',name='Volume'),row=2,col=1)
        else:fig.add_trace(go.Scatter(x=chart.index,y=chart.close.pct_change().abs(),name='Absolute return',line_color='#607b99'),row=2,col=1)
        if not past.empty:
            for direction,symbol,color in [('CE','triangle-up','#24b89a'),('PE','triangle-down','#f3bd68')]:
                s=past[(past.direction==direction)&(past.entry_time>=chart.index[0])]
                if not s.empty:fig.add_trace(go.Scatter(x=s.entry_time,y=s.entry,mode='markers',marker=dict(symbol=symbol,size=13,color=color),name=f'{direction} entry'),row=1,col=1)
            exits=closed[closed.exit_time>=chart.index[0]]
            if not exits.empty:fig.add_trace(go.Scatter(x=exits.exit_time,y=exits.exit,mode='markers',marker=dict(symbol='x',size=12,color='#e65d74'),name='Exit'),row=1,col=1)
        fig.update_layout(height=510,template='plotly_dark',paper_bgcolor='#0b111c',plot_bgcolor='#0b111c',font_color='#bdcde0',xaxis_rangeslider_visible=False,margin=dict(l=5,r=5,t=20,b=5),legend=dict(orientation='h',y=1.1))
        st.plotly_chart(fig,use_container_width=True,key='desk_price')
    with right:
        st.markdown('#### AI SURVEILLANCE')
        try:
            if strategy=='AI-filtered':
                @st.cache_resource(show_spinner=False)
                def fit(raw,start):return train_model(load_bars(io.BytesIO(raw)).iloc[:start],min_rows=250)
                model,metrics=fit(raw,start)
                obs=observe(visible,name,model)
            else:obs=observe(visible,name)
            st.write('**Market state:**',obs.get('trend','unknown'))
            st.write('**Volatility:**',obs.get('volatility','unknown'))
            probs=obs.get('model_probabilities',{})
            if probs:
                for side in ('UP','DOWN','FLAT'):st.progress(min(1.,max(0.,float(probs.get(side,0)))),text=f'{side}  {100*float(probs.get(side,0)):.1f}%')
                st.caption('Uncalibrated model estimates, not guaranteed probabilities.')
            else:st.caption('Select AI-filtered to activate historical model scoring.')
        except Exception as exc:st.warning(f'AI panel unavailable: {exc}')
        st.divider();st.markdown('#### RISK GATE')
        st.error('BROKER EXECUTION DISABLED')
        st.write('Data integrity: CSV replay')
        st.write('Open positions:',len(active))
        st.write('Daily loss circuit breaker: not connected')
        st.write('Option-chain liquidity: unavailable')
    t1,t2,t3=st.tabs(['ORDER BLOTTER','POSITIONS / EQUITY','DATA & DIAGNOSTICS'])
    with t1:
        if past.empty:st.info('No signals filled in the replay so far.')
        else:st.dataframe(past[['entry_time','exit_time','direction','entry','stop','target','exit','exit_reason','net_underlying_points']].tail(100),use_container_width=True,hide_index=True)
        st.download_button('EXPORT CLOSED TRADES',closed.to_csv(index=False).encode(),f'{name.lower()}_desk_trades.csv','text/csv')
    with t2:
        if not active.empty:st.dataframe(active[['direction','entry_time','entry','stop','target']],hide_index=True,use_container_width=True)
        else:st.caption('No active simulated positions.')
        if len(eq):st.line_chart(pd.DataFrame({'Realized index points':eq.values},index=closed.exit_time),height=220)
        else:st.caption('Equity curve appears after a closed trade.')
    with t3:
        st.json({'mode':'historical replay','instrument':name,'candles_loaded':len(bars),'candles_revealed':i+1,'strategy':strategy,'execution_enabled':False,'model_validation':'experimental','point_cost_assumption':cost})
        st.caption('Replay assumes next-bar entries, conservative stop-first fills and no real options contract execution. Historical results do not establish a profitable edge.')
terminal()
