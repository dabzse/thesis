# Egyetemi állás- és szakmai gyakorlati hely kereső rendszer

---

## 1. Projekt cél

Egy Django alapú webalkalmazás fejlesztése, amely:

- Hallgatók számára állás- és szakmai gyakorlati lehetőségeket biztosít
- Munkáltatók számára hirdetéskezelést tesz lehetővé
- Koordinátorok számára adminisztrációs felületet biztosít
- Több ezer egyidejű felhasználó kezelésére alkalmas

---

## 2. Technológiai döntések

- Backend: Django
- Nézetek: CBV (ClassBasedView)
- ORM optimalizálás: select_related, prefetch_related
- DB: PostgreSQL
- FK policy: PROTECT referenciaadatokra
- Kódstílus: snake_case
- Minőség: Ruff (Linter & Formatter), SonarQube
- Frontend: Django template (minimális JS + Bootstrap)

---

## 3. Domain modell állapot

### Referencia adatok

[X] Country modell  
[X] Region modell  
[X] City modell  
[X] PostalCode modell  
[X] related_name="postal_codes"  
[X] db_index a PostalCode.code mezőn  
[X] PROTECT törlési korlátozás  

---

### Lista nézet

[X] CityListView (ListView)  
[X] Szűrés Q objektummal  
[X] Lapozás  
[X] select_related optimalizálás  
[X] prefetch_related optimalizálás  

---

## 4. Fő funkcionális modulok

### 4.1 Felhasználókezelés

[x] Custom User modell  
[x] Szerepkör (Role) rendszer (student, employer, coordinator, admin)  
[x] Regisztráció (Faker generálással megvan, login/ki-be lépés üzemel)  
[x] Login / Logout  

### 4.2 Hallgatói profil

[x] StudentProfile modell  
[x] Profil szerkesztés (csak bemutató, jelenlegi adatok írásvédettek)  
[x] Lakóhely kapcsolás City-hez (PostalCode hivatkozással)  

### 4.3 Munkáltatói modul

[x] EmployerProfile modell  
[x] JobOffer modell  
[x] Hirdetés létrehozás  
[x] Hirdetés szerkesztés  

### 4.4 Jelentkezési rendszer

[x] Application modell  
[x] Egyedi constraint (1 diák / 1 aktív gyakorlat)  
[x] Jelentkezés létrehozása (max 5 aktív)  
[x] Jelentkezések megtekintése  
[x] Jelentkezési státuszok frissítése (cég által)  
[x] Automatikus lejelentkeztetés felvétel esetén ("Elkelt")  

### 4.5 Jogosultsági rendszer

[x] Role-based mixin (LoginRequired + UserPassesTest bázisán)  
[x] View szintű védelem  
[x] Queryset szintű szűrés  

### 4.6 Koordinátori modul (Moderáció)

[x] Meglévő hirdetések jóváhagyása / elutasítása  
[x] Koordinátori Dashboard (Cégek és diákok félévváltóval: 1 aktív van, bemutatni jó)  
[x] Hirdetések életciklus kezelése (klónozás módosításnál)  

### 4.7 Szakmai gyakorlat követőrendszer (Gyakorlati napló)

[x] InternshipLog modell és egyedi napi duplikáció szűrés (UniqueConstraint)  
[x] Diák funkciók (napi bontású bejegyzés, szerkesztés, összesített progress bar)  
[x] Munkáltatói hitelesítési funkciók (digitális ellenőrzés)  
[x] Biztonságos 6-jegyű Authenticator-stílusú kód alapú elektronikus aláírás, brute-force védelemmel  
[x] Session időtúllépés és navbarba épített automatikus visszaszámláló rendszer  
[x] Koordinátori lezárás, szöveges értékelés és véglegesítés  
[x] Hivatalos, nyomtatható A4-es PDF export (CSS Print formázással) dinamikus e-aláírásokkal  

---

## 5. Nem funkcionális követelmények

[X] ORM optimalizálás (select_related, prefetch_related)
[X] Pagination
[X] I18N (Többnyelvűség: HU/EN)
[X] Többlépcsős digitális hitelesítési rendszer

---

## 6. Jövőbeli tervek (Roadmap - MVP után)

- [ ] Neptun hitelesítés
- [ ] Félévek kezelése
- [ ] Több szak kezelése
- [ ] Valódi authenticator (TOTP) a digitális aláíráshoz
  - [ ] Különálló alkalmazásként készül el, remélhetőleg záróvizsgáig meg is valósul
- [ ] Jobb PDF export
- [ ] Értesítési rendszer (email, in-app)
- [ ] Index audit és DB szintű teljesítményelemzés (EXPLAIN ANALYZE)
- [ ] Per-view és adat-szintű Caching stratégia
- [ ] Deployment terv véglegesítése (Gunicorn + Nginx + Docker)
- [ ] Terheléses tesztelés (Load testing)
- [ ] **... és még sorolhatnám, mert egy ilyen rendszer sosem kész, csak van jelenlegi állapota**

---

## 6. Jelenlegi készültség

Architektúra alap: stabil (100%)  
Domain mag: JobOffer, Profilok, Jelentkezés és Közvetítő (Matching) rendszer stabil (100%)  
Internship Log: Teljes körű implementáció, PDF exporttal és e-aláírással (100%)  
Jogosultság: Szigorú role-based és owner-based védelem (100%)  
Core flow: Teljes életciklus támogatott (Hirdetés -> Jelentkezés -> Felvétel -> Naplózás -> Lezárás)  

Becsült készültség: 100% (MVP / Prototípus fázis lezárva)  
