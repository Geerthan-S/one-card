# Future scope

The README keeps three deployment paths (CPGRAMS as a layer, X through the ministry's own handle, RailMadad). This page has their full plans and every other planned feature. Nothing here is built yet. Back to the [README](../README.md).

## Future scope

Each feature below is planned after the hackathon. Features 1 to 3 (X, CPGRAMS and Rail Madad) are the deployment paths the README keeps, and each has a fourth part, what it costs. The others have three parts.

### 1. Complaints from X (Twitter)


**What is the feature.** A citizen posts about a problem on X (Twitter), for example a post tagging One Card's account ("@OneCardIndia garbage not picked up in Adyar"; the handle is only an example), and it lands in One Card like a report from the web form, with a reply carrying their tracking number. Citizens already complain to officials on X: the IIIT Delhi set [Citizen Centric Complaints and Grievances on Twitter](https://doi.org/10.17632/w2cp7h53s5.1) (Agarwal, Mittal and Sureka, CC BY 4.0) is made of complaint tweets posted to four Government of India accounts, @RailMinIndia, @IncomeTaxIndia, @DelhiPolice and @dtpTraffic, and two other real sets listed under Data hold 4,535 [Indian Railways complaint tweets](https://huggingface.co/datasets/faizmubeen/indian_railways_complaint_tweets) and 648 [Indian transport grievance tweets](https://github.com/sohampoddar26/indian-transport-snam).

**Who owns the app.** The real deployment is a ministry's or city's own handle, for example one that already takes complaints on X, owning the X developer app, so citizens keep tagging the account they already use and its mentions are billed at X's cheaper "owned reads" rate. That rate applies only to mentions of the handle that owns the app, so One Card cannot cheaply read another account's mentions. A One Card handle of our own is only for the pilot.

**How it works.**
1. A citizen posts on X and tags the handle (the ministry's in a deployment, One Card's own in the pilot).
2. One Card's server reads the post through X's API.
3. Numbers, emails and handles are masked, as on the form.
4. One Param 2 embedding call turns the post into a vector, the same single call a form report gets.
5. That vector sends it to a department, groups it onto a card with the same problem in the same area (in any language), and rates its urgency, with no other model.
6. One Card replies to the post with the tracking number, which the citizen types into Track my complaint.

**How we will implement it.**
1. **Account.** The ministry's or city's handle on X (in the pilot, a One Card handle), and a developer app in X's Developer Console owned by that same handle, on X's pay-per-use plan (credits bought in advance, no subscription). Because the handle owns the app, reading its own mentions is billed at X's cheaper "owned reads" rate (see What it costs).
2. **Reading tagged posts.** A background job calls X's mentions endpoint for the handle (`GET /2/users/{id}/mentions`) on a short timer, asking only for posts newer than the last one it saw, so each post is read once. Each post goes into the same intake as the web form. The area is taken from the text; if none is found, the reply asks for it.
3. **Replying.** One reply per post (`POST /2/tweets`, as a reply to that post) with the department and the tracking number as plain text, for example "Your complaint is with the Solid Waste department. Your tracking number is …". The reply carries no link: the One Card website is in the handle's profile, because a post with a link costs about 13 times more (see What it costs).
4. **Spend limit.** A daily cap on X calls, like the cap One Card already has on Param 2 calls, and an alert before the prepaid credits run out.
5. **Safeguards.** Spam and repeats are caught by the existing grouping (a copied post joins the same card), nothing is stored beyond what the form keeps, and X's developer terms are followed.

**What it costs (in Indian rupees).** X charges per post read and per post created. The prices below are from [X's official API pricing page](https://docs.x.com/x-api/getting-started/pricing), checked on 16 December 2026, converted at 1 US dollar = ₹92.27 (Wise mid-market rate, 16 December 2026, 20:21 UTC).

| For 1,000 citizens | X's price per post | Cost in US dollars | Cost in rupees |
| --- | --- | --- | --- |
| Read 1,000 posts that tag One Card, through the handle's own mentions ("owned reads") | $0.001 | $1 | ₹92.27 |
| Read 1,000 posts at X's standard read rate ("Posts: Read"), for example if they are not read through the handle's own mentions | $0.005 | $5 | ₹461.35 |
| Reply to 1,000 citizens with the tracking number as plain text ("Post: Create") | $0.015 | $15 | ₹1,384.05 |
| Reply to 1,000 citizens with a tracking link ("Post: Create (with URL)") | $0.200 | $200 | ₹18,454.00 |

So for 1,000 complaints, reading them and replying with the tracking number as text costs about **₹1,476** ($16). Replying with a link instead costs about **₹18,546** ($201), which is why the reply carries the number and not a link.

Notes:
- X's page says "Prices are subject to change", and the current rates are in X's Developer Console. The rupee figures move with the exchange rate.
- X also lists "Post: Create (summoned)" at $0.010 a post (₹922.70 per 1,000), but its page does not say what counts as summoned, so this plan does not count on it.
- X's page does not say which read rate its search and filtered-stream endpoints use, which is why the plan reads through the handle's own mentions.
- X does not charge again for the same post read twice in one day (UTC), and the pay-per-use plan is capped at 3 million post reads a month; more needs an Enterprise plan.
- These are X's charges only. Bank or card fees for paying in dollars, and taxes, are not included.

### 2. A routing layer inside CPGRAMS

**What is the feature.** One Card's routing could sit inside CPGRAMS, the national grievance portal run by DARPG, so a grievance in any Indian language goes to the right ministry, department or state office and repeats about the same problem are joined. CPGRAMS handles over 3 lakh grievances a month (see [Why it's useful for India](how-it-works.md#why-its-useful-for-india)). One Card is not connected to CPGRAMS today and has no partnership with DARPG; this is a proposal.

**What already exists.** CPGRAMS already assigns a ministry automatically (Samadhan Didi, 2026) and analyses themes after the fact (IGMS 2.0). One Card adds the step between them: it spots that ten grievances in six languages are one problem in one place, puts them on one card, and puts emergencies first, before an officer opens any of them. It runs on one Param 2 Embedding call per grievance and does not replace either system. CPGRAMS does not use One Card or BharatGen today.

**How it works.** Each new CPGRAMS grievance gets the same single Param 2 call a One Card report gets. Its vector picks the office from each office's short description, joins it with earlier grievances about the same problem in the same area, and rates its urgency, before an officer opens it.

**How we will implement it.**
1. Show DARPG the routing scores on its own past grievances, with its permission.
2. An agreement with DARPG, since we found no public API for CPGRAMS.
3. Run One Card's routing as a service that CPGRAMS calls on each new grievance; officers can still change any office it picks.

**What it costs.** No public API or price for it that we could find, so there is no API fee: access needs an agreement (MoU) with DARPG. Our own cost is one Param 2 embedding call per complaint, so 1,000 calls per 1,000 complaints; we found no published price for Param 2 Embedding, so we can't give a rupee figure for it yet. Hosting is the same small server One Card runs on today.

### 3. Rail Madad, the railways' complaint platform

**What is the feature.** Rail Madad is the Ministry of Railways' complaint platform for passengers, freight and parcel, taking complaints by the 139 helpline, its website and app, and X. East Coast Railway alone received 35,507 complaints through it in 2025-26 by early August 2025 ([PIB, 8 August 2025](https://www.pib.gov.in/PressReleasePage.aspx?PRID=2154388)). One Card could route these the same way. One Card is not connected to Rail Madad today; this is a proposal.

**How it works.** Each complaint, in any language, gets one Param 2 call. Its vector sends it to the right railway team (cleanliness, catering, security, medical and so on), joins repeats about the same train or station onto one card, and puts emergencies such as a medical case first.

**How we will implement it.**
1. Write a two-sentence description per Rail Madad complaint type and test routing on the 4,535 real [Indian Railways complaint tweets](https://huggingface.co/datasets/faizmubeen/indian_railways_complaint_tweets) already listed under Data.
2. An agreement with the Ministry of Railways (Railway Board), since we found no public API for Rail Madad.
3. Run One Card's routing as a service that Rail Madad calls on each new complaint; railway staff can still change any team it picks.

**What it costs.** No public API or price for it that we could find, so there is no API fee: access needs an agreement (MoU) with the Ministry of Railways. Our own cost is one Param 2 embedding call per complaint, so 1,000 calls per 1,000 complaints; we found no published price for Param 2 Embedding, so we can't give a rupee figure for it yet. Hosting is the same small server One Card runs on today.

### 4. Complaints from WhatsApp


**What is the feature.** A citizen sends a WhatsApp message about a problem to One Card's number, and it lands in One Card like a report from the web form.

**How it works.**
1. The WhatsApp message reaches One Card's server.
2. Numbers, emails and handles are masked, as on the form.
3. One Param 2 embedding call turns the message into a vector, the same single call a form report gets.
4. That vector sends it to a department, groups it onto a card with the same problem in the same area (in any language), and rates its urgency, with no other model.
5. One Card replies in the same chat with a tracking number and a link to Track my complaint.

**How we will implement it.**
1. **Account.** A verified WhatsApp Business number.
2. **Intake.** The WhatsApp Cloud API webhook passes each incoming text to the same intake as the web form, with the area taken from the text or asked for in a reply.
3. **Replies.** The WhatsApp Cloud API sends the tracking link back.
4. **Safeguards.** Rate limits per number, spam and repeats caught by the existing grouping, nothing stored beyond what the form keeps, and WhatsApp's terms followed.

**What it costs.** Not priced yet. We have not checked WhatsApp Business Platform charges for India, so this plan gives no figure.

### 5. Outbreak radar


**What is the feature.** An early alert for a public-health risk such as dengue, raised when the same kind of problem appears in different languages across cities, for example stagnant water reported in Tamil in Chennai, mosquitoes in Bengali in Kolkata and overflowing drains in Marathi in Mumbai.

**How it works.** Param 2 puts reports with the same meaning close together whatever the language, so the saved vectors of reports from several cities can be compared. When reports close to a health signal rise in more than one city at once, the health department gets an alert listing the cities, languages and cards.

**How we will implement it.**
1. Write a few example sentences per health signal (stagnant water, mosquitoes, overflowing drains), embedded once, as the urgency examples are today.
2. Compare each report's saved vector with them, so it adds no Param 2 call per report.
3. Extend the early warning, which already compares the last day with the week before across scripts and areas, to compare across cities.
4. Send the alert to a health department desk, through feature 7.

### 6. A login per department


**What is the feature.** Each department's officers sign in and see only their own queue, with a city-level view for supervisors. Today one shared officer login sees every department.

**How it works.** An officer's login carries their department and ward, and every page shows only the cards of that department; a supervisor login sees all of them.

**How we will implement it.** One login per officer with a role per department and ward, the dashboard filter already built by department applied from the login, and a record of every change to a card.

### 7. An alert to the department's desk


**What is the feature.** When a new card reaches a department, or an early warning fires, a mail or SMS goes to that department's desk with the card's link, so the department does not have to open the dashboard to see new cards.

**How it works.** When a card is created or moved to a department, or an early warning is raised, One Card sends one message to that department's desk.

**How we will implement it.** A desk address and number per department on the Departments page, and a mail or SMS service called when a card is created or moved or a warning fires. No model call.

### 8. A fix-by deadline per complaint type


**What is the feature.** Each department sets a deadline for each complaint type, for example a few days for a broken streetlight, in line with the state's public-service time limits and the resolution deadlines of the central grievance portal (CPGRAMS).

**How it works.** A card not fixed in time turns red and moves up to a senior officer.

**How we will implement it.** A deadline per complaint type stored with each department, and a daily check of open cards against it. This needs no model call: it is dates and the department's own rules.

### 9. A link to the city's existing grievance system


**What is the feature.** Each card is filed in the city's current grievance portal under that department, so officers keep one inbox and the citizen can follow it there.

**How it works.** When a card gets its department, One Card files it in the portal and keeps the portal's reference on the card.

**How we will implement it.** Through the portal's own interface where it has one, agreed with the city that runs it.

### 10. "How was this fixed before?"


**What is the feature.** When an officer opens a new card, One Card shows the closest complaints already marked fixed, which department fixed them and how long it took.

**How it works.** It compares the new card's saved vectors with those of fixed cards, the same comparison Ask in any language makes, so it needs no other model and no new Param 2 call.

**How we will implement it.** It needs a city's record of which department closed each complaint and when; the real data we have has no fix history yet. With that record loaded, the card page lists the closest fixed cards.

State and city complaint apps One Card could plug into are listed at the end of this page, under [Government complaint apps](#government-complaint-apps).


## Government complaint apps

All of these are run by a government body, and none publishes an API that we could find. To plug One Card into any of them we need that body's approval or a tie-up (a partnership or MoU) with it. Once that is in place, One Card can route the complaints each one receives, with one Param 2 call per complaint, and no API fee. One Card is not connected to any of them today. Bengaluru comes first because our 306 real test complaints are from Bengaluru.

| State | App | What it is | Used in | Run by |
| --- | --- | --- | --- | --- |
| Karnataka | [Sahaaya 2.0](https://www.deccanherald.com/india/karnataka/bengaluru/single-window-system-to-track-civic-complaints-across-agencies-4069729) | Civic complaint app | Bengaluru | Greater Bengaluru Authority |
| Tamil Nadu | [Namma Chennai](https://cscl.co.in/namma-chennai-app/) | Civic complaint app | Chennai | Greater Chennai Corporation and Chennai Smart City Limited |
| Tamil Nadu | [CM Helpline, Mudhalvarin Mugavari (1100)](https://services.india.gov.in/service/detail/file-your-grievance-tamil-nadu) | State grievance helpline and portal | All of Tamil Nadu | Government of Tamil Nadu |
| Telangana | [MyCURE](https://telanganatoday.com/ghmcs-mycure-replaces-older-myghmc-platform-for-citizens-to-report-civic-issues) (replaced MyGHMC) | Civic complaint app | Hyderabad | Greater Hyderabad Municipal Corporation |
| Delhi | [MCD-311](https://apps.apple.com/in/app/mcd-311/id1626991180) | Civic complaint app | Delhi | Municipal Corporation of Delhi |
| Maharashtra | [MyBMC](https://apps.apple.com/in/app/mybmc/id982888250) | City services and complaint app | Mumbai | Brihanmumbai Municipal Corporation |
| Rajasthan | [Rajasthan Sampark](https://services.india.gov.in/service/detail/rajasthan-sampark-portal-1) | State grievance portal | All of Rajasthan | Government of Rajasthan |
| Uttar Pradesh | [Jansunwai (IGRS)](https://jansunwai.up.nic.in/resources/pdf/IGRSGO/IGRSSHASANADESH.PDF) | State grievance portal | All of Uttar Pradesh | Government of Uttar Pradesh |
