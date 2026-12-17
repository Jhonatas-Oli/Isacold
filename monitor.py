import os, json, re, urllib.request, urllib.parse, unicodedata
from pathlib import Path
from html.parser import HTMLParser
from xml.etree import ElementTree as ET
from email.utils import parsedate_to_datetime
from datetime import datetime, timezone, timedelta
from urllib.error import HTTPError

class Visible(HTMLParser):
    def __init__(self):
        super().__init__()
        self.skip=0
        self.parts=[]
    def handle_starttag(self, tag, attrs):
        if tag in ("script","style","noscript"): self.skip+=1
    def handle_endtag(self, tag):
        if tag in ("script","style","noscript"): self.skip=max(0,self.skip-1)
    def handle_data(self, data):
        if not self.skip and data.strip(): self.parts.append(" ".join(data.split()))

def send(message):
    try:
        url="https://api.telegram.org/bot"+os.environ["TELEGRAM_BOT_TOKEN"]+"/sendMessage"
        data=urllib.parse.urlencode({"chat_id":os.environ["TELEGRAM_CHAT_ID"],"text":message,"disable_web_page_preview":"true"}).encode()
        with urllib.request.urlopen(url,data=data,timeout=25) as response:
            if not json.load(response).get("ok"): raise RuntimeError()
    except Exception:
        raise RuntimeError("Falha no Telegram. Confira os secrets e envie /start ao bot.") from None

def normalize(text):
    return "".join(c for c in unicodedata.normalize("NFKD",text.casefold()) if not unicodedata.combining(c))

sources={
    "Agenda oficial Coldplay":"https://www.coldplay.com/tour/",
    "Notícias oficiais Coldplay":"https://www.coldplay.com/news/",
    "Ticketmaster Brasil":"https://www.ticketmaster.com.br/list/Shows",
    "Google Notícias (RSS)":"https://news.google.com/rss/search?"+urllib.parse.urlencode({"q":"Coldplay (Brasil OR Brazil) (show OR ingressos OR tour) when:7d","hl":"pt-BR","gl":"BR","ceid":"BR:pt-419"}),
    "Bing Notícias (RSS)":"https://www.bing.com/news/search?"+urllib.parse.urlencode({"q":"Coldplay Brasil show ingressos","format":"rss","setlang":"pt-BR"})
}
region=re.compile(r"\b(brasil|brazil|sao paulo|rio de janeiro|belo horizonte|curitiba|brasilia|porto alegre|recife|salvador|fortaleza|manaus|belem|goiania|florianopolis|vitoria|campinas|natal|maceio|joao pessoa|teresina|sao luis|aracaju|cuiaba|campo grande|palmas|macapa|boa vista|rio branco|porto velho)\b")

def check(name,url):
    req=urllib.request.Request(url,headers={"User-Agent":"Isacold/1.1 (personal public concert monitor)"})
    with urllib.request.urlopen(req,timeout=25) as response:
        raw=response.read(4000000)
        if "(RSS)" in name:
            root=ET.fromstring(raw)
            if root.tag.lower()!="rss": raise RuntimeError("Resposta não é RSS")
            hits=[]
            for item in root.findall("./channel/item"):
                title=item.findtext("title") or ""
                norm=normalize(title)
                if "coldplay" not in norm or not region.search(norm): continue
                if re.search(r"\\b(tributo|tribute|cover|candlelight)\\b",norm): continue
                try:
                    date=parsedate_to_datetime(item.findtext("pubDate") or "")
                    if date.tzinfo is None: date=date.replace(tzinfo=timezone.utc)
                    if date<datetime.now(timezone.utc)-timedelta(days=7): continue
                except (ValueError,TypeError): continue
                link=item.findtext("link") or ""
                hits.append(title+"\n"+link)
            return list(dict.fromkeys(hits))[:15]
        parser=Visible()
        parser.feed(raw.decode("utf-8",errors="replace"))
    parts=parser.parts
    if len(" ".join(parts))<100: raise RuntimeError("Conteúdo insuficiente")
    hits=[]
    for i,part in enumerate(parts):
        norm=normalize(part)
        relevant=bool(region.search(norm)) if name.startswith("Agenda") else bool(re.search(r"\bcoldplay\b",norm))
        if not relevant: continue
        snippet=" ".join(parts[max(0,i-2):i+3])[:650]
        if name.startswith("Notícias") and not region.search(normalize(snippet)): continue
        if name.startswith("Agenda") and re.search(r"\b(store|shop|privacy|copyright)\b",normalize(snippet)): continue
        if name=="Ticketmaster Brasil" and re.search(r"\b(tribute|tributo|cover|candlelight)\b",normalize(snippet)): continue
        if snippet not in hits: hits.append(snippet)
    return hits[:15]

def main():
    path=Path("state.json")
    previous=json.loads(path.read_text()) if path.exists() else {}
    current=dict(previous)
    status=[]
    for name,url in sources.items():
        try:
            hits=check(name,url)
        except Exception as error:
            status.append(name+": falha de leitura ("+(str(error.code) if isinstance(error,HTTPError) else type(error).__name__)+")")
            continue
        old=previous.get(url,[])
        fresh=[h for h in hits if h not in old]
        if fresh:
            send("🔔 Isacold | Possível novidade sobre Coldplay no Brasil\n"+name+"\n\n"+"\n\n".join(fresh[:4])[:2800]+"\n\n"+url+"\nConfira a data, o local e a venda na fonte. Menção não confirma show ou estoque.")
        current[url]=list(dict.fromkeys(old+hits))[-200:]
        status.append(name+": "+str(len(hits))+" menções candidatas")
    if os.environ.get("TEST_MESSAGE")=="true":
        send("✅ Isacold | Teste de conexão\n"+"\n".join(status)+"\nAusência de menções não garante ausência de anúncios.\nhttps://www.coldplay.com/tour/")
    if not any("falha de leitura" in s for s in status):
        current.pop("_outage",None)
    elif all("falha de leitura" in s for s in status):
        if not previous.get("_outage") and os.environ.get("TEST_MESSAGE")!="true":
            send("⚠️ Isacold: todas as fontes estão indisponíveis. Monitoramento não validado.")
        current["_outage"]=True
    path.write_text(json.dumps(current,ensure_ascii=False,sort_keys=True,indent=2)+"\n")
    print("\n".join(status))

if __name__=="__main__":
    main()
