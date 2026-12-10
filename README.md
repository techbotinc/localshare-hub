# LocalShare Hub — Phone ⇄ PC Files + Clipboard

Termux (phone) par chalne wala local server. Koi pip install nahi chahiye, sirf Python 3.

## Termux me chalana (Phone = Server)

```bash
# 1) Storage permission (sirf pehli dafa)
termux-setup-storage

# 2) Is folder me jao jahan server.py hai, phir:
python3 server.py

# Custom port chahiye to:
python3 server.py 8080
```

Server start hote hi terminal me address ayega, jese:
```
👉  http://192.168.1.10:8000
```

## PC se connect karna
1. Phone aur PC **ek hi WiFi** par hon — ya phone ka **Hotspot ON** karke PC ko us se connect karo
2. PC ke browser (Chrome/Edge) me wahi address kholo: `http://192.168.x.x:8000`
3. Wahan se:
   - **Clipboard:** text paste karke "Send Clipboard" → phone par wohi page refresh/copy
   - **Files:** upload karo → dusri device se Download

## Phone se PC ki taraf
- Phone ke browser me bhi wohi address khula rakho (ya Termux wali device par `127.0.0.1:8000`)
- Upload ki hui files isi folder ke `shared/` me jati hain
- Termux me files dekhna: `ls shared/`

## PC par chalana ho to (dusra option)
PC par Python ho to wahan bhi `python server.py` — phir phone ke browser me PC ka IP kholo.

## Band karna
Termux terminal me `CTRL + C`

## Tips
- Windows Firewall / pehli dafa PC par prompt aye to Allow karna
- Badi video/file bhi chalegi — browser upload progress dikhayega
- Server sirf local network par hai, internet par nahi jata
