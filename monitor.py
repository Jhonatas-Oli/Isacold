import os, json, urllib.request, urllib.parse, datetime
from pathlib import Path

def request(url, data=None):
    req=urllib.request.Request(url, data=data, headers={"User-Agent":"Isacold/1.0"})
    with urllib.request.urlopen(req, timeout=30) as response:
        return json.load(response)

def send(message):
    token=os.environ["TELEGRAM_BOT_TOKEN"]
    data=urllib.parse.urlencode({"chat_id":os.environ["TELEGRAM_CHAT_ID"],"text":message,"disable_web_page_preview":"true"}).encode()
    try:
        result=request("https://api.telegram.org/bot"+token+"/sendMessage",data)
        if not result.get("ok"): raise RuntimeError("Telegram recusou mensagem")
    except Exception:
        raise RuntimeError("Falha no Telegram; confira os secrets e envie /start ao bot.") from None

def main():
    key=os.environ["TICKETMASTER_API_KEY"]
    path=Path("state.json")
    previous=json.loads(path.read_text()) if path.exists() else {}
    current={}
    page=0
    while True:
        params=urllib.parse.urlencode({"apikey":key,"keyword":"Coldplay","countryCode":"BR","size":100,"page":page,"classificationName":"music"})
        try:
            result=request("https://app.ticketmaster.com/discovery/v2/events.json?"+params)
        except Exception:
            raise RuntimeError("Falha na consulta Ticketmaster; confira a chave e os limites da API.") from None
        for event in result.get("_embedded",{}).get("events",[]):
            artists=event.get("_embedded",{}).get("attractions",[])
            if not any(a.get("name","").strip().casefold()=="coldplay" for a in artists):
                continue
            dates=event.get("dates",{})
            start=dates.get("start",{})
            venues=event.get("_embedded",{}).get("venues",[])
            venue=venues[0] if venues else {}
            current[event["id"]]={"nome":event.get("name"),"data":start.get("localDate"),"hora":start.get("localTime"),"cidade":venue.get("city",{}).get("name"),"local":venue.get("name"),"status":dates.get("status",{}).get("code"),"vendas":event.get("sales",{}),"precos":event.get("priceRanges",[]),"link":event.get("url")}
        page+=1
        if page>=result.get("page",{}).get("totalPages",0): break
    for eid,event in current.items():
        if previous.get(eid)!=event:
            public=event["vendas"].get("public",{})
            prices="; ".join(str(p.get("min","?"))+" a "+str(p.get("max","?"))+" "+str(p.get("currency","")) for p in event["precos"])
            send("🎵 Isacold | Novo anúncio ou alteração\n"+str(event["nome"])+"\nCidade: "+str(event["cidade"] or "Não informada")+"\nData: "+str(event["data"] or "Não divulgada")+" "+str(event["hora"] or "")+"\nStatus: "+str(event["status"] or "Não informado")+"\nVenda geral (UTC): "+str(public.get("startDate") or "Não divulgada")+"\nPré-vendas: "+("; ".join(str(p.get("name",""))+": "+str(p.get("startDate","")) for p in event["vendas"].get("presales",[])) or "Não divulgadas")+"\nPreços: "+(prices or "Não divulgados")+"\n"+str(event["link"] or "https://www.coldplay.com/tour/")+"\nFonte: Ticketmaster Discovery. Status não garante estoque.")
    if os.environ.get("TEST_MESSAGE")=="true":
        send("✅ Isacold: conexão funcionando. Eventos encontrados na API Ticketmaster Brasil: "+str(len(current))+". Ausência de resultados não exclui anúncios em outras fontes. Agenda oficial: https://www.coldplay.com/tour/")
    path.write_text(json.dumps({**previous,**current},ensure_ascii=False,sort_keys=True,indent=2)+"\n")

if __name__=="__main__":
    main()
