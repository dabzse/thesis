# Egyetemi állás- és gyakorlati hely kereső rendszer

## EPIC 0 – Referencia adatok (KÉSZ)

Prioritás: P0  
Sprint: Sprint 0 (lezárt)  

[X] Country modell  
[X] Region modell  
[X] City modell  
[X] PostalCode modell  
[X] related_name="postal_codes"  
[X] db_index a PostalCode.code mezőn  
[X] FK policy: PROTECT  
[X] CityListView (ListView)  
[X] Q alapú szűrés  
[X] Pagination  
[X] select_related optimalizálás  
[X] prefetch_related optimalizálás  

---

## EPIC 1 – Custom User és szerepkör rendszer

Prioritás: P0 (kritikus)  
Sprint: Sprint 1  

[x] Custom User modell (AbstractUser)  
[x] Role mező (TextChoices: student, employer, coordinator)  
[x] settings.AUTH_USER_MODEL beállítása  
[x] Migráció generálása  
[x] Migráció futtatása  
[x] Admin regisztráció  
[x] Role indexelése  
[x] Alap unit teszt a role mezőre  

Definition of Done:

- Migráció stabil
- Linter hibamentes
- Új user adminból létrehozható

---

## EPIC 2 – Profil modulok

Prioritás: P1  
Sprint: Sprint 2  

### StudentProfile

[x] StudentProfile modell  
[x] OneToOne kapcsolat User-rel  
[x] Lakóhely FK (City)  
[x] Profil szerkesztő UpdateView (Read-only adatokkal)  
[-] Bio módosítás (Későbbre parkoltatva)  
[-] Önéletrajz (CV) feltöltés (Későbbre parkoltatva)  
[x] Form validáció  
[x] Saját profil védelme (user only)  
[x] Migráció  

### EmployerProfile

[x] EmployerProfile modell  
[x] OneToOne kapcsolat User-rel  
[x] Cégadat mezők  
[x] Migráció  
[x] Admin regisztráció  

---

## EPIC 3 – Álláshirdetés domain

Prioritás: P1  
Sprint: Sprint 3  

[x] JobOffer modell  
[x] FK EmployerProfile  
[x] FK City (PostalCode-ra módosítva)  
[x] Leírás mező  
[x] created_at mező  
[x] is_active mező  
[x] is_approved mező  
[x] Indexek beállítása  
[x] Migráció  

### CRUD

[x] CreateView (employer only)  
[x] UpdateView (owner only)  
[x] Saját hirdetések ListView  
[x] select_related optimalizálás  
[x] Prefetch optimalizálás  

---

## EPIC 4 – Jelentkezési rendszer

Prioritás: P1  
Sprint: Sprint 4  

[x] Application modell  
[x] FK Student (User)  
[x] FK JobOffer  
[x] created_at mező  
[x] Unique constraint (student, job_offer)  
[x] Migráció  

### Funkciók

[x] Jelentkezés gomb (student only)  
[x] Jelentkezés létrehozása  
[x] Saját jelentkezések listázása  
[x] Employer nézet: jelentkezők listája  
[x] Jogosultság ellenőrzés  
[x] Query optimalizálás  
[x] Jelentkezési limit ellenőrzés (MAX_ACTIVE_APPLICATIONS)  
[x] Automatikus lejelentkeztetés ("Elkelt" / withdrawn_auto) elfogadáskor  

---

## EPIC 5 – Jogosultsági rendszer

Prioritás: P2  
Sprint: Sprint 5  

[x] RoleRequiredMixin  
[x] StudentRequiredMixin  
[x] EmployerRequiredMixin  
[x] CoordinatorRequiredMixin  
[x] View szintű védelem  
[x] Queryset szintű role szűrés  
[x] Unauthorized redirect  
[x] Tesztelés  

---

## EPIC 6 – Keresési rendszer (Job keresés)

Prioritás: P2  
Sprint: Sprint 6  

[x] JobListView  
[x] Q alapú keresés (title, description)  
[x] Város szerinti szűrés  
[x] Szak specifikus szűrés (IT vs Non-IT a `study_program` alapján)  
[x] Régió szerinti szűrés  
[x] Pagination  
[x] select_related optimalizálás  
[x] Index audit a keresett mezőkre  
[x] Többnyelvűségi támogatás (I18N: HU/EN)  
[x] Monoton rendszeróra-független és tab-szinkronizált munkamenet-időzítő  
[ ] Rendezési opció paraméterrel  

---

## EPIC 7 – Moderáció és admin

Prioritás: P3  
Sprint: Sprint 7  

[x] Jóváhagyó nézet (coordinator only)  
[x] is_approved logika implementálása  
[x] approved_by mező  
[x] approved_at mező  
[x] Moderációs lista  
[x] Audit mezők dokumentálása  

---

## EPIC 8 – Szakmai gyakorlat követőrendszer

Prioritás: P1  
Sprint: Sprint 8  

[x] `InternshipLog` modell regisztrálása (`application` FK + dátum, óra, leírás)  
[x] Diák felület: napló írás, szerkesztés, összesített órák vs kötelező órák progress bar  
[x] Mentor felület: diák munkanaplójának lekérdezése cégen belül  
[x] Koordinátori Dashboard: napló betekintő ("Read-only" mode)  
[x] Kétlépcsős "Digitális Aláírás": Időkorlátos 6-jegyű kód modal generátorral  
[x] Validálás a teljesítésről / UI visszajelzések  
[x] Gyakorlat lezárása és koordinátori véglegesítés megjegyzés csatolásával  
[x] Dinamikus, szerveroldali PDF generálás (WeasyPrint)  
[x] Dokumentum védelem (tulajdonosi jelszó: Neptun kód)  
[x] Egyedi azonosító rendszer (UUID + Serial #) hitelesítéshez  
[x] Beágyazott "Inter" betűkészletek az offline/konzisztens megjelenésért  
[x] PDF specifikus metaadatok (Author: Edu_Jobs)  
[x] Exportálható, A4 méretű hivatalos PDF generálása e-aláírásokkal  
[x] 0 órás gyakorlat lezárás támogatása indoklással  
[x] PDF nyomtatás előtti biztonsági modal (alert helyett)  

---

## EPIC 9 – Koordinátori kérelmek (Önkéntes vállalás)

Prioritás: P2  
Sprint: Sprint 9  

[x] `CoordinatorRequest` modell (pending, accepted, rejected, withdrawn, forwarded)  
[x] Koordinátori vállalás gomb a cégprofilon  
[x] Dashboard értesítési panel a kérelmeknek  
[x] Elfogadás/Elutasítás/Továbbítás logika  
[x] Automatikus visszavonás ("elkelt"), ha valaki elfogadta  
MVP állapot: TELJES (A koordinátorok közötti feladatmegosztás rugalmassá vált)  

---

[x] Valós idejű (badge alapú) értesítési központ a Navbar-on  
[x] Automatikus triggerek minden kritikus üzleti eseményhez  
[x] Olvasatlan értesítések kezelése (Mark as read)  
[x] `Notification` modell és központi helper utility  

[x] Manuális "Összes megjelölése olvasottként" funkció (AJAX)  
[x] Intelligens számlálókezelés a navigációs sávban  
[x] Jelentkezési és koordinátori események integrációja  

MVP állapot: TELJES (A proaktív tájékoztatás és a felhasználói kontrol biztosított)  

---

## EPIC 11 – Teljesítmény és skálázhatóság

[x] Ruff linter és formázó integráció (flake8 leváltása)  
[x] `pyproject.toml` alapú modern konfiguráció  
[x] Szigorú LF sorvégződés és kódstílus kényszerítés  
[x] Többnyelvűségi támogatás (I18N: HU/EN) beállítása (Middleware + URL + Navbar)  
[x] Monoton rendszeróra-független és tab-szinkronizált munkamenet-időzítő  
[ ] EXPLAIN ANALYZE dokumentálása  
[ ] N+1 audit minden listanézetre  
[ ] Per-view caching  
[ ] Deployment terv (Gunicorn + Nginx)  
[ ] Load testing terv  
[ ] Skálázhatósági fejezet dokumentációba  
