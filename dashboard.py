"""Historical replay UI. Index-point research simulation, NEVER live execution."""
import io
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots
from simulate import load_bars, replay
from ai_observer import train_model, observe

st.set_page_config(page_title='Sophy Quant | Replay', page_icon='📈', layout='wide')
st.title('Sophy Quant · Market Replay')
mode=st.sidebar.radio('Market mode',['Simulation','Real market (read-only)'])
if mode!='Simulation':
    st.warning('Real market is not connected. No broker orders can be placed.'); st.stop()
st.sidebar.caption('Research only. Results are underlying index points, NOT option premium P&L.')
file=st.sidebar.file_uploader('Upload 3-minute OHLCV CSV',type='csv')
if file is None:
    st.info('Upload a historical CSV with time/open/high/low/close (volume optional).'); st.stop()
try:
    raw=file.getvalue(); df=load_bars(io.BytesIO(raw))
except Exception as exc:
    st.error(f'Invalid CSV: {exc}'); st.stop()
if len(df)<300:
    st.error('At least 300 candles required for a holdout simulation.'); st.stop()
name=st.sidebar.selectbox('Instrument',['SENSEX','NIFTY'])
strategy=st.sidebar.radio('Strategy',['Rules-only','AI-filtered'])
speed=st.sidebar.select_slider('Candles per second',options=[1,2,5,10,20,50],value=5)
window=st.sidebar.slider('Visible chart candles',50,300,150,step=25)
cost=st.sidebar.number_input('Round-trip cost (index-point assumption)',min_value=0.0,value=0.0,step=0.5)
start_fraction=.65
start=max(50,int(len(df)*start_fraction))

@st.cache_data(show_spinner='Running historical simulation...')
def run_test(raw,name,ai,cost):
    bars=load_bars(io.BytesIO(raw))
    return replay(bars,name,ai=ai,cost_points=cost,start_fraction=start_fraction)

try:
    trades,report=run_test(raw,name,strategy=='AI-filtered',cost)
except Exception as exc:
    st.error(f'Simulation failed: {exc}'); st.stop()
ledger=pd.DataFrame(trades)
if not ledger.empty:
    for c in ['entry_time','exit_time','signal_time']:
        ledger[c]=pd.to_datetime(ledger[c],utc=True)

fingerprint=(file.name,hash(raw),name,strategy,cost)
if st.session_state.get('replay_fingerprint')!=fingerprint:
    st.session_state.update(replay_fingerprint=fingerprint,replay_cursor=start,replay_playing=False)

@st.fragment(run_every='1s')
def display():
    n=len(df)
    if st.session_state.replay_playing:
        st.session_state.replay_cursor=min(n-1,st.session_state.replay_cursor+speed)
        if st.session_state.replay_cursor==n-1:st.session_state.replay_playing=False
    a,b,c,d,e=st.columns([1,1,1,1,6])
    with a:
        if st.button('▶ Play',disabled=st.session_state.replay_playing):
            st.session_state.replay_playing=True;st.rerun(scope='fragment')
    with b:
        if st.button('⏸ Pause',disabled=not st.session_state.replay_playing):
            st.session_state.replay_playing=False;st.rerun(scope='fragment')
    with c:
        if st.button('⏭ Step'):
            st.session_state.replay_playing=False;st.session_state.replay_cursor=min(n-1,st.session_state.replay_cursor+1);st.rerun(scope='fragment')
    with d:
        if st.button('↺ Reset'):
            st.session_state.replay_playing=False;st.session_state.replay_cursor=start;st.rerun(scope='fragment')
    with e:
        seek=st.slider('Seek',min_value=start,max_value=n-1,value=st.session_state.replay_cursor,key='seek_widget')
        if seek!=st.session_state.replay_cursor:
            st.session_state.replay_cursor=seek;st.session_state.replay_playing=False;st.rerun(scope='fragment')
    i=st.session_state.replay_cursor
    visible=df.iloc[:i+1]
    now=visible.index[-1]
    past=ledger[ledger.entry_time<=now] if not ledger.empty else ledger
    closed=past[past.exit_time<=now] if not past.empty else past
    active=past[past.exit_time>now] if not past.empty else past
    realized=float(closed.net_underlying_points.sum()) if not closed.empty else 0.
    winners=int((closed.net_underlying_points>0).sum()) if not closed.empty else 0
    winrate=100*winners/len(closed) if len(closed) else 0.
    peak=0.;max_dd=0.;running=0.
    for value in closed.net_underlying_points if not closed.empty else []:
        running+=value;peak=max(peak,running);max_dd=max(max_dd,peak-running)
    st.caption(f'{name} · {now} · Candle {i+1:,}/{n:,} · {"PLAYING" if st.session_state.replay_playing else "PAUSED"}')
    k=st.columns(5)
    for col,label,val in zip(k,['Close','Realized index points','Closed trades','Win rate','Max drawdown (points)'],[f'{visible.close.iloc[-1]:,.2f}',f'{realized:+,.2f}',str(len(closed)),f'{winrate:.1f}%',f'{max_dd:,.2f}']):col.metric(label,val)
    chart=df.iloc[max(0,i-window+1):i+1]
    fig=make_subplots(rows=2,cols=1,shared_xaxes=True,vertical_spacing=.045,row_heights=[.8,.2])
    fig.add_trace(go.Candlestick(x=chart.index,open=chart.open,high=chart.high,low=chart.low,close=chart.close,name='3-minute OHLC'),row=1,col=1)
    if 'volume' in chart and chart.volume.sum()>0:
        fig.add_trace(go.Bar(x=chart.index,y=chart.volume,name='Volume',marker_color='#64748b'),row=2,col=1)
    else:
        fig.add_trace(go.Scatter(x=chart.index,y=chart.close.pct_change().abs(),name='Absolute return',mode='lines'),row=2,col=1)
    if not past.empty:
        entries=past[past.entry_time>=chart.index[0]]
        for direction,symbol,color in [('CE','triangle-up','#22c55e'),('PE','triangle-down','#f59e0b')]:
            subset=entries[entries.direction==direction]
            if not subset.empty:
                fig.add_trace(go.Scatter(x=subset.entry_time,y=subset.entry,mode='markers',marker=dict(symbol=symbol,size=13,color=color,line=dict(color='#111827',width=1)),name=f'{direction} entry',customdata=subset[['stop','target']].values,hovertemplate='Entry %{y:.2f}<br>Stop %{customdata[0]:.2f}<br>Target %{customdata[1]:.2f}<extra></extra>'),row=1,col=1)
        exits=closed[closed.exit_time>=chart.index[0]]
        if not exits.empty:
            fig.add_trace(go.Scatter(x=exits.exit_time,y=exits.exit,mode='markers',marker=dict(symbol='x',size=11,color='#ef4444'),name='Exit',customdata=exits[['exit_reason','net_underlying_points']].values,hovertemplate='Exit %{y:.2f}<br>%{customdata[0]}<br>Net %{customdata[1]} points<extra></extra>'),row=1,col=1)
    fig.update_layout(height=550,template='plotly_dark',xaxis_rangeslider_visible=False,margin=dict(l=10,r=10,t=20,b=5),legend=dict(orientation='h',y=1.08))
    st.plotly_chart(fig,use_container_width=True,key='replay_chart')
    left,right=st.columns([1,1])
    with left:
        st.subheader('AI observation')
        # Train only on pre-test history. This model does not see future replay candles.
        if strategy=='AI-filtered':
            @st.cache_resource(show_spinner=False)
            def fitted_model(raw,start):
                return train_model(load_bars(io.BytesIO(raw)).iloc[:start],min_rows=250)
            try:
                model,metrics=fitted_model(raw,start)
                obs=observe(visible,name,model)
                probs=obs.get('model_probabilities',{})
                st.write(f"**Trend:** {obs.get('trend','unknown')} | **Volatility:** {obs.get('volatility','unknown')}")
                for label in ['UP','DOWN','FLAT']:
                    st.progress(float(probs.get(label,0)),text=f'{label}: {100*probs.get(label,0):.1f}%')
                st.caption(f"Historical holdout accuracy: {metrics['accuracy']:.1%}; majority-class baseline: {metrics['majority_baseline']:.1%}. Probabilities are uncalibrated.")
            except Exception as exc:st.warning(f'AI unavailable: {exc}')
        else:
            obs=observe(visible,name)
            st.write(f"**Trend:** {obs.get('trend','unknown')} | **Volatility:** {obs.get('volatility','unknown')}")
            st.caption('Choose AI-filtered to view model probability estimates.')
    with right:
        st.subheader('Portfolio replay')
        if not active.empty:
            for _,t in active.iterrows():
                side=1 if t.direction=='CE' else -1
                unrealized=side*(float(visible.close.iloc[-1])-float(t.entry))
                st.info(f"OPEN {t.direction} | entry {t.entry:.2f} | stop {t.stop:.2f} | target {t.target:.2f} | unrealized {unrealized:+.2f} index points")
        else:st.write('No open simulated position')
        if not closed.empty:
            eq=closed.net_underlying_points.cumsum()
            st.line_chart(pd.DataFrame({'Cumulative realized index points':eq.values},index=closed.exit_time),height=180)
        else:st.caption('Equity curve appears after the first completed simulated trade.')
    st.subheader('Trade ledger')
    st.dataframe(past[['entry_time','exit_time','direction','entry','stop','target','exit','exit_reason','net_underlying_points']].tail(30) if not past.empty else pd.DataFrame(),use_container_width=True,hide_index=True)
    st.download_button('Download completed trade ledger CSV',data=closed.to_csv(index=False).encode(),file_name=f'{name.lower()}_replay_trades.csv',mime='text/csv')
    st.caption('Simulation uses a fixed historical strategy with next-bar entry and conservative stop-first assumptions. Stops/targets are evaluated on index OHLC, not options. Open trade P&L is a mark-to-market estimate in index points. Seeking backwards reconstructs the state; it does not change past trades. No broker orders are sent.')
display()
