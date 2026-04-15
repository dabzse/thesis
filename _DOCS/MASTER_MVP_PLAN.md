# Egyetemi állás- és gyakorlati hely kereső rendszer

Cél: Diplomára alkalmas, működő, védhető rendszer.  
Nem cél: Teljes enterprise funkcionalitás.  

---

## EPIC 0 – Referencia adatok

Prioritás: KÉSZ  
Sprint: Lezárt  

[X] Country modell  
[X] Region modell  
[X] City modell  
[X] PostalCode modell  
[X] related_name="postal_codes"  
[X] PROTECT policy  
[X] db_index postal code mezőn  
[X] CityListView  
[X] Pagination  
[X] ORM optimalizálás  

MVP állapot: TELJES  

---

## EPIC 1 – Custom User és szerepkör

Prioritás: KRITIKUS  
Sprint: 1  

[x] Custom User (AbstractUser)  
[x] Role mező (student, employer, coordinator)  
[x] AUTH_USER_MODEL beállítás  
[x] Migráció stabilizálás  
[x] Admin integráció  
[x] Role index  
[X] E-mail alapú login  

[x] Extra audit mezők  
[-] Profilkép feltöltés  
[x] Céglogó feltöltés  

MVP állapot: TELJES (Custom User + Role + Profilok)  
Custom User + Role működik  

---

## EPIC 2 – Profil rendszer

Prioritás: MAGAS  
Sprint: 2  

### Student

[x] StudentProfile modell  
[x] OneToOne kapcsolat User-rel  
[x] Lakóhely FK City  
[x] Profil szerkesztés (UpdateView)  
[x] PDF generálás  

[-] Önéletrajz feltöltés  
[-] Több szak megadása  

### Employer

[x] EmployerProfile modell  
[x] OneToOne kapcsolat  
[x] Alap cégadatok  
[x] Céglogó  

[-] Weboldal validáció  
[-] Több telephely kezelés  

MVP állapot: profil létrehozható és szerkeszthető, céglogó támogatva  

---

## EPIC 3 – Álláshirdetés rendszer

Prioritás: MAGAS  
Sprint: 3  

[x] JobOffer modell  
[x] FK EmployerProfile  
[x] FK City (PostalCode)  
[x] Leírás  
[x] created_at  
[x] is_active  
[x] is_approved (koordinátor UI még nincs, de a mező létezik)  
[x] approved_by  
[x] approved_at  

[-] Több kategória  
[-] Címkézés  

### CRUD

[x] CreateView  
[x] UpdateView  
[x] Saját hirdetések listázása  
[x] Hirdetés archiválás (módosításkor klónozással)  

[-] Soft delete  

MVP állapot: KÉSZ (Hirdetés létrehozható és szerkeszthető)  

---

## EPIC 4 – Jelentkezési rendszer

Prioritás: MAGAS  
Sprint: 4  

[x] Application modell  
[x] FK Student  
[x] FK JobOffer  
[x] Unique constraint (student, job_offer)  
[x] Jelentkezés létrehozása  
[x] Saját jelentkezések listázása  
[x] Employer: jelentkezők listázása  
[x] Jelentkezési státusz (pending/accepted/rejected/withdrawn_auto)  
[x] Jelentkezési limit ellenőrzés a diákok számára  
[x] Automatikus lejelentkeztetés (más helyen elfogadva)  

[-] Jelentkezés visszavonása (?)  
[-] E-mail értesítés  

MVP állapot: Diák csak korlátozottan tud jelentkezni, munkáltató látja a jelentkezést és tudja módosítani a státuszt, az automatikus visszavonás működik  

---

## EPIC 5 – Jogosultsági rendszer és Moderáció

Prioritás: MAGAS  
Sprint: 5  

[x] RoleRequiredMixin  
[x] StudentRequiredMixin  
[x] EmployerRequiredMixin  
[x] CoordinatorRequiredMixin  
[x] View protection  
[x] Saját objektum védelme (owner check)  
[x] Coordinator dashboard (Cégek és Diákok félévszűrővel)  
[x] Szemeszter (Félév) alapú szűrések és limitek (max 5)  
[x] Automatikus "Elkelt" státusz kezelése  
[x] Módosított hirdetések archiválása / klónozása  

[-] Részletes permission rendszer (további finomítás)  

MVP állapot: A jogosultságok működnek, a moderáció és az életciklus automatizmusok elkészültek  

---

## EPIC 6 – Állás keresés

Prioritás: KÖZEPES  
Sprint: 6  

[x] JobListView  
[x] Q alapú keresés (title + description)  
[x] Város szerinti szűrés  
[x] Pagination  
[x] select_related optimalizálás  
[x] Régió szerinti szűrés  
[-] Rendezési opciók  

[-] Full-text search  
[-] Elasticsearch  

MVP állapot: Hallgató tud keresni és szűrni  

---

## EPIC 7 – Nem létfontosságú bővítések

Prioritás: NEM MVP  
Sprint: Később  

[x] Többnyelvűsítés (I18N)  

[-] Statisztikai dashboard  

[-] Neptun hitelesítés  
[x] Kvíz modul (különálló alkalmazásként készült)  
[-] Ajánlórendszer  
[-] Automatikus matching algoritmus  
[-] E-mail értesítések  
[-] Load testing automatizálás  
[-] Cache rendszer  
[-] Deployment automatizálás  

MVP állapot: NEM SZÜKSÉGES a diplomához  

---

## EPIC 8 – Szakmai gyakorlat követőrendszer (Gyakorlati napló)

Prioritás: MAGAS  
Sprint: 8  

[x] `InternshipLog` modell létrehozása  
[x] Diák nézetek: naplóbejegyzések listázása, rögzítése, szerkesztése  
[x] Munkáltatói nézet: diák napi tevékenységének jóváhagyása  
[x] Koordinátori nézet (read-only)  
[x] Jelszó/Gomb alapú "Digitális Aláírás" (Authenticator-stílusú modal kódkéréssel és időzítővel)  
[x] Kötelező és teljesített óraszámok arányos megjelenítése (Progress bar)  
[x] Duplikáció szűrés napi szinten (UniqueConstraint)  
[x] Context-aware Navbar és inaktív "Naplóm" védelem  
[x] Automatikus Session Timer (Kijelentkezés inaktivitás esetén)  
[x] Gyakorlat lezárása és koordinátori véglegesítés  
[x] Dinamikus, szerveroldali PDF generálás (WeasyPrint) jelszavas védelemmel  
[x] Dokumentum hitelesítés (UUID és Serial rendszer)  

MVP állapot: TELJES (A papíralapú jelentések digitalizálva, hitelesítve)  

---

## EPIC 9 – Koordinátori kérelmek és delegáció

Prioritás: KÖZEPES  
Sprint: 9  

[x] Önkéntes koordinátori vállalás  
[x] Kérelmek kezelése (Elfogadás, Elutasítás, Továbbítás)  
[x] Pozíció és Cég szintű koordinátor átadás  
[x] Értesítési rendszer a dashboardon  

MVP állapot: TELJES (A koordinátorok közötti feladatmegosztás rugalmassá vált)  

---

## EPIC 10 – Proaktív Értesítési Rendszer

Prioritás: KÖZEPES (MVP finomítás)  
Sprint: 10  

[x] Belső értesítési központ (badge alapú)  
[x] Triggerek minden szerepkörhöz (diák, cég, koordinátor)  
[x] Valós idejű olvasatlan számláló  
[x] Manuális tömeges olvasottnak jelölés (User Control)  

MVP állapot: TELJES (A proaktív tájékoztatás biztosított)  

---

## EPIC 11 – Talent Search & Recruiter Outreach

Prioritás: KÖZEPES (Proaktív recruitment)  
Sprint: 11  

[x] Hallgatók keresése / Talent Search (relevancia alapú szűrés: IT / non-IT)  
[x] Státusz indikátorok (Available, Occupied, Recruitment-specific statuses)  
[x] Recruiter Outreach: Tömeges értesítés küldése ("Érdeklődés")  
[x] Perszisztens kijelölés (sessionStorage) lapozás közben is  
[x] Outreach kvóta kezelése (nyitott pozíciók alapján)  
[x] Interaktív bulk action bar és visszaigazoló modal  

MVP állapot: TELJES (A cégek aktívan kereshetnek és megszólíthatják a jelölteket)  

---

## MVP definíció

A rendszer akkor tekinthető diplomára késznek, ha:

- [x] Custom User működik
- [x] Role rendszer működik
- [x] "Diák regisztrál"
- [x] Munkáltató regisztrál
- [x] Munkáltató hirdetést hoz létre
- [x] Diák jelentkezik
- [x] Munkáltató látja a jelentkezést
- [x] Keresés és szűrés működik (alap szinten)
- [x] Jogosultságok rendben vannak
- [x] Szakmai gyakorlati napló és hitelesítés (EPIC 8)
- [x] Koordinátori feladatkezelés (EPIC 9)
- [x] Proaktív értesítési rendszer (EPIC 10)
- [x] Többnyelvűsítés (I18N) alapjai (EPIC 7)

---

## Reális készültségi becslés

Most: 100% (Minden MVP funkció, értesítések, i18n és publikus oldalak KÉSZ)  
MVP teljesítés után: 100% (A rendszer készen áll az élesítésre)  
Bővítésekkel: 100%+  
