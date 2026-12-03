import os, sys, subprocess
from pathlib import Path
import streamlit as st
from dotenv import load_dotenv
from pip_agent import Pip, ROOT
load_dotenv(ROOT/'.env')
st.set_page_config(page_title='Sophy Quant | Pip',layout='wide')
st.title('Sophy Quant / PIP')
st.caption('Quantitative research agent • historical paper only • no live orders')
pip=Pip(); ev=pip.evidence(); report=ev['report']
a,b,c=st.columns(3); a.metric('Broker','Disconnected'); b.metric('Closed paper trades',report.get('closed_trades','—') if isinstance(report,dict) else '—'); c.metric('Conversation','LLM configured' if os.getenv('OPENAI_API_KEY') else 'Offline commands')
chat,research=st.tabs(['Pip conversation','Historical execution'])
with chat:
    for m in pip.history():
        with st.chat_message(m['role']): st.text(m['content'])
    if q:=st.chat_input('Ask Pip or type /status'):
        pip.ask(q); st.rerun()
with research:
    st.warning('Local CSV replay only. No live trading. Results are estimates.')
    sensex=st.text_input('SENSEX CSV path'); nifty=st.text_input('NIFTY CSV path'); contracts=st.text_input('Option contracts CSV path'); synthetic=st.checkbox('Data is synthetic',value=True)
    if st.button('Run autonomous paper replay',disabled=not (contracts and (sensex or nifty))):
        args=[sys.executable,str(ROOT/'autonomous.py'),'--contracts',contracts,'--out',str(pip.results)]
        for flag,val in [('--sensex',sensex),('--nifty',nifty)]:
            if val: args.extend([flag,val])
        if synthetic: args.append('--synthetic')
        try:
            with st.spinner('Running historical replay'):
                r=subprocess.run(args,cwd=ROOT,capture_output=True,text=True,timeout=300)
            if r.returncode: st.error(r.stderr[-4000:])
            else: st.success('Replay completed'); st.rerun()
        except subprocess.TimeoutExpired: st.error('Replay timed out')
    st.json(ev)
