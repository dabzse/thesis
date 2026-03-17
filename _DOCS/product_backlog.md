# Product Backlog

## Kritikus architektúra

[x] Custom User modell (AbstractUser)  
[x] Role mező (TextChoices)  
[x] Migrációk stabilizálása  
[x] Admin integráció  

---

## Core domain

[x] EmployerProfile modell  
[x] JobOffer modell  
[x] JobOffer státusz mező (is_active / is_approved)  
[x] Application modell  
[x] Unique constraint (student, job_offer)  
[x] Foreign key index audit  

---

## Jogosultsági rendszer

[x] RoleRequiredMixin (Login + UserPassesTest mixinekkel megoldva)  
[x] StudentRequiredMixin  
[x] EmployerRequiredMixin  
[x] CoordinatorRequiredMixin  
[x] View protection  
[x] Queryset filtering by role  

---

## Hallgatói funkciók

[x] StudentProfile modell  
[x] Profil szerkesztés  
[x] Álláslista nézet  
[x] Állás keresés (Q alapú)  
[x] Szakirány szerinti "okos" szűrés (IT / non-IT választás)  
[x] Város szerinti szűrés  
[x] Pagination optimalizálás  
[x] Jelentkezési limit ellenőrzés (max 5 nyitott hely)  
[x] Automatikus lejelentkeztetés ("Elkelt" státusz kezelése)  

---

## Munkáltatói funkciók

[x] Hirdetés létrehozás (CreateView)  
[x] Hirdetés szerkesztés (UpdateView)  
[x] Saját hirdetések listázása  
[x] Jelentkezők listázása  

---

## Admin és moderáció

[x] Jóváhagyási rendszer  
[x] Audit mezők (approved_by, approved_at)  
[x] Koordinátori Dashboard (Cégek és Diákok áttekintése)  
[x] Félév (Semester) alapú szűrés és limitációk  
[x] Hirdetések megváltoztathatatlanságának biztosítása (Klónozás jelentkezés esetén)  
[ ] Rendszerszintű statisztika  

## Szakmai gyakorlat követőrendszer

[x] `InternshipLog` modell létrehozása  
[x] Diák nézetek: naplóbejegyzések listázása, rögzítése, szerkesztése  
[x] Munkáltatói nézet: diák napi tevékenységének jóváhagyása  
[x] Koordinátori nézet (read-only)  
[x] Jelszó/Gomb alapú "Digitális Aláírás" (Authenticator-stílusú modal)  
[x] Kötelező és teljesített óraszámok arányos megjelenítése (Progress bar)  
[x] Koordinátori lezárás és megjegyzés fűzése (véglegesítés)  
[x] PDF alapú hivatalos, nyomtatható igazolás generálása (WeasyPrint)  
[x] Jelszavas dokumentumvédelem és hitelesítés (UUID/Serial rendszer)  

---

## Teljesítmény

[ ] Index audit  
[ ] EXPLAIN ANALYZE dokumentálása  
[ ] Caching stratégia  
[ ] Deployment terv (Gunicorn + Nginx)  
[ ] Load testing terv  

---

## Komplex munkáltatói onboarding

[x] Nem létező cég "on-the-fly" regisztrációja (pl. amikor diák hozza a céget)  
[x] Cég/Munkáltató hitelesítési (verification) folyamata (koordinátor általi jóváhagyás)  
[x] Átmeneti jogosultságok és "függőben lévő" (pending) cégstátusz kezelése  

---

## Kiterjesztett koordinátori jogkörök és delegálás

[x] Cég és a hozzá tartozó diákok adminisztratív átadása másik koordinátornak  
[x] Aláírási/Jóváhagyási jogkör delegálása (2-3 megadott helyettesítő koordinátor)  
[x] Kibővített Dashboard: Összes saját cég áttekintése külön fülön  
[x] Kibővített Dashboard: Delegált (helyettesített) cégek/diákok adminisztrálása külön fülön  
[x] Koordinátori önkéntes vállalási kérelem rendszer (CoordinatorRequest)  

---

## Proaktív közvetítés és matching

[x] Munkáltatói funkció: Diákok keresése meghirdetett pozícióhoz/projekthez  
[x] Munkáltatói funkció: "Ajánlat/Meghívó" küldése a diáknak (cég kezdeményez)  
[x] Diák funkció: Munkáltatói ajánlat elfogadása (gombnyomásra jelentkezés generálása) vagy elutasítása  
[x] Koordinátori funkció: Diák direkt kiajánlása adott munkáltatói pozícióra  

---

## Rendszerértesítések

[x] `Notification` modell és központi helper  
[x] Navbar integráció (unread badge)  
[x] Értesítési listaoldal interaktív elemekkel  
[x] Automatikus triggerek beépítése a workflow-kba (Student/Employer/Coordinator)  
[x] Tömeges "Összes megjelölése olvasottként" funkció (AJAX/Manual Control)  

---

## Nemzetköziesítés és UX (I18N)

[x] Többnyelvűség (HU/EN) támogatása (Settings + Middleware + Content)  
[x] Dinamikus nyelvváltó a Navbar-on zászlókkal  
[x] Monoton, tab-szinkronizált munkamenet időzítő ("golyóálló" UX)  
[x] PDF dokumentumok jelszavas védelme (Student integrity)  
