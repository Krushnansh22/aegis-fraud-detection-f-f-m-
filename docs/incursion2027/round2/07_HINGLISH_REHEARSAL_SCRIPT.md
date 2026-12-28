# 07 — Hinglish Rehearsal Script (optional, for internal practice)

**Kya hai ye:** `06_ENGLISH_VOICEOVER_SCRIPT.md` ka Hinglish (Roman Hindi + English) rehearsal version — team practice aur confidence ke liye. **Submission ke liye primary script English hai.** Agar aap Hinglish mein record karna chahte hain to sirf human voice use karein — **AI speech allowed nahi hai**. Silent MP4 waise hi submit karein; ye script optional hai.

**Timing:** wahi chapter timestamps jo video mein hain (`05_DEMO_VIDEO_TIMELINE.md`). Total ≈ 500–560 words; 270 seconds mein comfortable.

---

**[0:00 – 0:20 · Title & agenda]**
Hi everyone, hum hain Team Wandenreich, aur ye hai AEGIS version three — hamara working prototype mule-account networks trace karne ke liye. Agle saade chaar minute mein aap dekhoge real application locally chal raha hai, synthetic data par: transaction stream, real machine-learning scoring, mule-hub graph, ek investigation jo human se decide karwati hai, aur ek audit chain jo hum end mein re-verify karte hain. Sab kuch synthetic labelled hai — ye production ya bank deployment nahi hai.

**[0:20 – 0:40 · Overview]**
Ye hai seeded workspace: thirty-five accounts, eighty-nine transactions, teen verified baseline alerts, aur twelve prior-day legitimate payments jo already score ho chuke hain — zero flags ke saath. Dashboard seedha database se padhta hai, kuch bhi mocked nahi hai. Header mein notice dekhiye: scores investigations ko prioritize karte hain, ye calibrated fraud probabilities nahi hain.

**[0:40 – 1:20 · Live Monitoring]**
Live Monitoring prior-day stream ko follow karta hai. Outbox status operational hai, koi dead letters nahi hain, aur refresh snapshot ko current rakhta hai. Technical diagnostics mein hum raw snapshot metadata dekh sakte hain. Event filter ko transaction-ingested par karte hain to twelve captured events dikhte hain, har ek apne ledger fields ke saath khulta hai. Right side par Monitoring evidence hai — twenty analyst-review evidence cards jo consumer ne record kiye. Neeche hum ek legitimate customer ke liye account risk timeline load karte hain aur uske do transactions aur evidence dekhte hain.

**[1:20 – 2:00 · Detection & Scoring]**
Ab day-of wave. Simulator mein twenty-four-event mule scenario hai, abhi zero of twenty-four chal raha hai. Pehla tick: twelve legitimate payments. Outbox runner unhe uthata hai, stock consumer monitoring evidence record karta hai, aur ML service unhe score karti hai — twenty-four cumulative decisions, abhi bhi zero flags. Doosra tick: twelve events — full-drain transfers, ek hub sweep, aur ek cash-out. Kuch seconds mein hum thirty-six decisions par pahunchte hain: six flagged, six alerts. Phir Live Scoring: ek PaySim event real ML service se guzarta hai aur deta hai one hundred percent, critical — top driver hai full-drain flag. Screen ye bhi warn karti hai ki PaySim scores is simulator artifact se inflated hain.

**[2:00 – 2:40 · Graph]**
Graph Network Correlation mule hub ke ek hop ko explore karta hai. Chaudah accounts aur solah links dikhte hain: collectors, victims aur cash-out accounts. Hum zoom karte hain, view fit karte hain — aur page saaf likhta hai ki ye ek bounded view hai, poora customer network nahi.

**[2:40 – 3:20 · Investigation]**
Alerts page par chhe naye continuous-ML alerts teen verified baseline alerts ke upar hain. Flagged rows se hum hub sweep ke liye ek case banate hain, use kholte hain, aur case evidence aur synthetic-benchmark notice dekhte hain. Investigation results tab par hum mule hub ko target karke twelve-stage pipeline chalate hain. Ye ek fifth of a second mein khatam hoti hai. Fusion layer abstain karti hai: is runtime mein kuch deep layers unavailable hain, isliye ye automated decision ke bajaye human review recommend karti hai. Hum stage trace, evidence verification aur threat-memory matches dekhte hain. Phir analyst mule ko true positive confirm karta hai. Case resolved ho jata hai, aur timeline case, evidence aur completed investigation record karti hai.

**[3:20 – 3:50 · Architecture]**
Ye diagrams dikhate hain ki sab kaise juda hai: chaar local processes, tick se alert tak ka event path, dono scoring paths apni honest boundary ke saath, investigation workflow, data model, aur is profile mein kya enabled hai — aur kya deliberately off hai.

**[3:50 – 4:15 · Validation]**
System Health honest hai: temporal aur behavioral engines degraded hain, aur Kafka, feature store, Neo4j aur ClickHouse yahan disabled hain. Audit page hash chain ko re-verify karta hai: VERIFIED — case-decision aur investigation events ke saath. Signing configured nahi hai, aur page ye saaf batata hai. Models DEGRADED report karta hai: saat registered, zero verified artifacts.

**[4:15 – 4:30 · Closing]**
Aapne jo kuch bhi dekha, wo sab locally synthetic data par chala: koi bank integration nahi, koi autonomous decision nahi, aur koi production claim nahi. Repository, evidence aur voice-over script Round 2 folder mein hain. Thank you!

---

## Practice tips

- Chapter ke shuru mein bold timestamp dekhein: **0:40, 1:20, 2:00, 2:40, 3:20, 3:50, 4:15** — wahi lower-third ke saath sync points hain.
- "twenty-four cumulative decisions" ke baad ek chhota pause lein (screen par 24/24 dikhta hai), phir "Second tick" shuru karein.
- 2:40–3:20 sabse lamba section hai; "The fusion layer abstains" ke baad saans lein.
- Agar time kam pad raha ho: Architecture paragraph (3:20–3:50) ko chhota karein — English primary script ke saath record karna zyada safe hai.
- **No AI voice.** Sirf aapki apni aawaz.
