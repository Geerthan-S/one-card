"""The example meaning map: 400 generated Bengaluru complaints in the 22 scheduled languages, 5 problems over named wards.

They are test data, written for this map, and are kept in onecard/example_map.json only: never in the complaints table,
the officer queue or any count. Run against the live database (DATABASE_URL) with PARAM_API_KEY set:
    PYTHONPATH=. uv run --env-file .env python scripts/example_map.py
Param 2 Embedding reads the 400 texts in batches of 32 (13 calls, purpose "example map"), logged on the Model calls page;
the vectors are cached, so a second run makes no call. The script then lays the vectors out on a flat picture (numpy only)
and saves the positions, so opening the page reads that file and makes no model call.
"""
import json
from pathlib import Path

import numpy as np

LABEL = "Generated test complaints, written from the perspective of how real citizen complaints read."
OUT = Path("onecard/example_map.json")

PROBLEMS = {"water": "Water supply", "garbage": "Garbage", "roads": "Roads and potholes", "power": "Power cuts", "drains": "Blocked drains"}
WARDS = {"water": ["Hebbal", "Jayanagar", "Malleswaram", "Basavanagudi"],
         "garbage": ["HSR Layout", "Domlur", "Chickpet", "Gandhi Nagar", "Ulsoor"],
         "roads": ["Koramangala", "BTM Layout", "Marathahalli", "Varthur"],
         "power": ["JP Nagar", "Vijayanagar", "Kengeri", "Begur", "Bommanahalli"],
         "drains": ["Bellanduru", "Horamavu", "Domlur", "Basavanagudi"]}

# language: (name, {problem: template}, polite closing). {w} = ward, {d} = number of days.
LANGUAGES = {
    "as": ("Assamese", {"water": "{w}ত {d} দিনৰ পৰা টেপত পানী অহা নাই, খোৱা পানীও নাই।",
                        "garbage": "{w}ত ৰাস্তাৰ কাষত {d} দিনৰ পৰা আৱৰ্জনাৰ দ'ম পৰি আছে, কোনো লৈ যোৱা নাই, বৰ দুৰ্গন্ধ।",
                        "roads": "{w}ৰ মূল ৰাস্তাত ডাঙৰ গাঁত, {d} দিনৰ পৰা বাইক চালকসকল পৰি আছে।",
                        "power": "{w}ত {d} দিনৰ পৰা বাৰে বাৰে বিদ্যুৎ গৈ আছে, গোটেই ৰাতি লাইট নাথাকে।",
                        "drains": "{w}ত নলা বন্ধ হৈ গৈছে, {d} দিনৰ পৰা লেতেৰা পানী ৰাস্তাত বৈ আছে।"}, "অনুগ্ৰহ কৰি সোনকালে ঠিক কৰক।"),
    "bn": ("Bengali", {"water": "{w}-এ {d} দিন ধরে কলে জল আসছে না, খাওয়ার জলও নেই।",
                       "garbage": "{w}-এ রাস্তার ধারে {d} দিন ধরে আবর্জনার স্তূপ পড়ে আছে, কেউ তুলতে আসেনি, খুব দুর্গন্ধ।",
                       "roads": "{w}-এর বড় রাস্তায় বিশাল গর্ত, {d} দিন ধরে বাইক চালকরা পড়ে যাচ্ছে।",
                       "power": "{w}-এ {d} দিন ধরে বারবার বিদ্যুৎ চলে যাচ্ছে, সারা রাত আলো থাকে না।",
                       "drains": "{w}-এ নর্দমা বন্ধ হয়ে গেছে, {d} দিন ধরে নোংরা জল রাস্তায় বইছে।"}, "দয়া করে তাড়াতাড়ি ঠিক করুন।"),
    "brx": ("Bodo", {"water": "{w} आव {d} सान निफ्राय नलआव दै फैयाखै, लोंनो दैबो गैया।",
                     "garbage": "{w} आव लामा सेराव {d} सान निफ्राय गाज्रि दुबुं दं, सोरबाबो लानो फैयाखै, गोब्लाब गंसुं गोनां।",
                     "roads": "{w} नि गाहाय लामाआव गेदेर गाथा दं, {d} सान निफ्राय बाइक खालामग्राफोर गोग्लैयो।",
                     "power": "{w} आव {d} सान निफ्राय फारसे फारसे बिजुलि थांनाय, गासै हर सोरां गैया।",
                     "drains": "{w} आव नाला खावसिनो, {d} सान निफ्राय गाज्रि दै लामाआव बोहैयो।"}, "अननानै गोख्रैयै फजिनो।"),
    "doi": ("Dogri", {"water": "{w} च {d} दिनें शा नलके च पानी नेईं आवा करदा, पीने आह्‌ला पानी बी नेईं।",
                      "garbage": "{w} च सड़का दे कंढे {d} दिनें शा कूड़े दा ढेर पेदा ऐ, कोई चुक्कन नेईं आया, बड़ी बदबो ऐ।",
                      "roads": "{w} दी मुक्ख सड़का उप्पर बड्डा टोआ ऐ, {d} दिनें शा बाइक आह्‌ले डिग्गा करदे न।",
                      "power": "{w} च {d} दिनें शा बार-बार बिजली जंदी ऐ, सारी रात बत्ती नेईं रौंह्‌दी।",
                      "drains": "{w} च नाली बंद ऐ, {d} दिनें शा गंदा पानी सड़का उप्पर बगा करदा ऐ।"}, "मेहरबानी करियै छेती ठीक करो।"),
    "gu": ("Gujarati", {"water": "{w}માં {d} દિવસથી નળમાં પાણી આવતું નથી, પીવાનું પાણી પણ નથી.",
                        "garbage": "{w}માં રસ્તાની બાજુએ {d} દિવસથી કચરાનો ઢગલો પડ્યો છે, કોઈ ઉપાડવા આવ્યું નથી, ખૂબ દુર્ગંધ આવે છે.",
                        "roads": "{w}ના મુખ્ય રસ્તા પર મોટો ખાડો છે, {d} દિવસથી બાઇકવાળા પડી જાય છે.",
                        "power": "{w}માં {d} દિવસથી વારંવાર વીજળી જાય છે, આખી રાત લાઇટ નથી રહેતી.",
                        "drains": "{w}માં ગટર જામ છે, {d} દિવસથી ગંદુ પાણી રસ્તા પર વહે છે."}, "કૃપા કરીને જલ્દી ઠીક કરો."),
    "hi": ("Hindi", {"water": "{w} में {d} दिन से नल में पानी नहीं आ रहा है, पीने का पानी भी नहीं है।",
                     "garbage": "{w} में सड़क किनारे कचरे का ढेर {d} दिन से पड़ा है, कोई उठाने नहीं आया, बहुत बदबू है।",
                     "roads": "{w} की मुख्य सड़क पर बड़ा गड्ढा है, {d} दिन से बाइक वाले गिर रहे हैं।",
                     "power": "{w} में {d} दिन से बार-बार बिजली कट रही है, रात भर बत्ती नहीं रहती।",
                     "drains": "{w} में नाली जाम है, {d} दिन से गंदा पानी सड़क पर बह रहा है।"}, "कृपया जल्दी ठीक करें।"),
    "kn": ("Kannada", {"water": "{w}ನಲ್ಲಿ {d} ದಿನಗಳಿಂದ ನಲ್ಲಿಯಲ್ಲಿ ನೀರು ಬರುತ್ತಿಲ್ಲ, ಕುಡಿಯುವ ನೀರೂ ಇಲ್ಲ.",
                       "garbage": "{w}ನಲ್ಲಿ ರಸ್ತೆ ಬದಿಯಲ್ಲಿ {d} ದಿನಗಳಿಂದ ಕಸದ ರಾಶಿ ಬಿದ್ದಿದೆ, ಯಾರೂ ತೆಗೆದುಕೊಂಡು ಹೋಗಿಲ್ಲ, ತುಂಬಾ ದುರ್ವಾಸನೆ.",
                       "roads": "{w}ನ ಮುಖ್ಯ ರಸ್ತೆಯಲ್ಲಿ ದೊಡ್ಡ ಗುಂಡಿ ಇದೆ, {d} ದಿನಗಳಿಂದ ಬೈಕ್ ಸವಾರರು ಬೀಳುತ್ತಿದ್ದಾರೆ.",
                       "power": "{w}ನಲ್ಲಿ {d} ದಿನಗಳಿಂದ ಪದೇ ಪದೇ ಕರೆಂಟ್ ಹೋಗುತ್ತಿದೆ, ರಾತ್ರಿಯಿಡೀ ಲೈಟ್ ಇರುವುದಿಲ್ಲ.",
                       "drains": "{w}ನಲ್ಲಿ ಚರಂಡಿ ಕಟ್ಟಿಕೊಂಡಿದೆ, {d} ದಿನಗಳಿಂದ ಕೊಳಚೆ ನೀರು ರಸ್ತೆಯಲ್ಲಿ ಹರಿಯುತ್ತಿದೆ."}, "ದಯವಿಟ್ಟು ಬೇಗ ಸರಿಪಡಿಸಿ."),
    "ks": ("Kashmiri", {"water": "{w} منٛز چھُ {d} دۄہن پٮ۪ٹھ نلس منٛز آب نہٕ یِوان، چیٚنہٕ خٲطرٕ آب تہِ چھُنہٕ۔",
                        "garbage": "{w} منٛز سڑکِ کِنارس پؠٹھ چھُ {d} دۄہن پٮ۪ٹھ گنٛدگی ہُنٛد ڈیر پیومُت، کانٛہہ چھُنہٕ تُلنہٕ آمُت۔",
                        "roads": "{w} کِس اہم سڑکِ پؠٹھ چھُ بوڈ کھڈ، {d} دۄہن پٮ۪ٹھ چھِ بائیک والؠ پیوان۔",
                        "power": "{w} منٛز چھےٚ {d} دۄہن پٮ۪ٹھ بار بار بِجلی گژھان، رات بھر چھُنہٕ گاشہٕ آسان۔",
                        "drains": "{w} منٛز چھےٚ نالہٕ بنٛد، {d} دۄہن پٮ۪ٹھ چھُ گنٛدٕ آب سڑکِ پؠٹھ پَکان۔"}, "مہربٲنی کٔرِتھ کٔرِو جلدی ٹھیک۔"),
    "gom": ("Konkani", {"water": "{w} वाठारांत {d} दीस नळाक उदक येना, पियेवपाचें उदकूय ना.",
                        "garbage": "{w} वाठारांत रस्त्याच्या कुशीक {d} दीस कोयराचो रास पडला, कोणूच उखलूंक आयलो ना, खूब घाण येता.",
                        "roads": "{w} वाठाराच्या मुखेल रस्त्यार व्हडलो खड्डो आसा, {d} दीस बायकवाले पडटात.",
                        "power": "{w} वाठारांत {d} दीस परत परत वीज वता, सगळी रात दिवे नात.",
                        "drains": "{w} वाठारांत गटार बंद जालां, {d} दीस घाणेरें उदक रस्त्यार व्हांवता."}, "उपकार करून बेगीन बरें करात."),
    "mai": ("Maithili", {"water": "{w} मे {d} दिन सँ नल मे पानि नहि आबि रहल अछि, पीबाक पानि सेहो नहि अछि।",
                         "garbage": "{w} मे सड़कक कात मे {d} दिन सँ कचराक ढेर पड़ल अछि, केओ उठाबय नहि आयल, बड्ड दुर्गन्ध अछि।",
                         "roads": "{w}क मुख्य सड़क पर पैघ खाधि अछि, {d} दिन सँ बाइक बला खसि रहल छथि।",
                         "power": "{w} मे {d} दिन सँ बेर-बेर बिजली चलि जाइत अछि, भरि राति बत्ती नहि रहैत अछि।",
                         "drains": "{w} मे नाला जाम अछि, {d} दिन सँ गंदा पानि सड़क पर बहि रहल अछि।"}, "कृपया जल्दी ठीक करू।"),
    "ml": ("Malayalam", {"water": "{w}ൽ {d} ദിവസമായി പൈപ്പിൽ വെള്ളം വരുന്നില്ല, കുടിവെള്ളവും ഇല്ല.",
                         "garbage": "{w}ൽ റോഡരികിൽ {d} ദിവസമായി മാലിന്യക്കൂമ്പാരം കിടക്കുന്നു, ആരും എടുക്കാൻ വന്നില്ല, വല്ലാത്ത ദുർഗന്ധം.",
                         "roads": "{w}ലെ പ്രധാന റോഡിൽ വലിയ കുഴിയുണ്ട്, {d} ദിവസമായി ബൈക്ക് യാത്രക്കാർ വീഴുന്നു.",
                         "power": "{w}ൽ {d} ദിവസമായി കൂടെക്കൂടെ കറന്റ് പോകുന്നു, രാത്രി മുഴുവൻ വെളിച്ചമില്ല.",
                         "drains": "{w}ൽ ഓട അടഞ്ഞിരിക്കുന്നു, {d} ദിവസമായി മലിനജലം റോഡിലൂടെ ഒഴുകുന്നു."}, "ദയവായി വേഗം ശരിയാക്കുക."),
    "mni": ("Manipuri", {"water": "{w}দা নুমিৎ {d} নি তাপদা কলদা ইশিং লাক্তে, থক্নবা ইশিং ফাওবা লৈতে।",
                         "garbage": "{w}দা লম্বীগী নাকতা নুমিৎ {d} নি তাপদা অনাবা মৈথুম অমা লৈরি, কনানা লৌথোক্লোই, য়াম্না মনম মন্থো।",
                         "roads": "{w}গী অচৌবা লম্বীদা অচৌবা খুং অমা লৈ, নুমিৎ {d} নি তাপদা বাইক তৌবশিং তাদুনা লৈ।",
                         "power": "{w}দা নুমিৎ {d} নি তাপদা মতম চুপ্পা মৈ থোকই, অহিং পুম্বদা মঙাল লৈতে।",
                         "drains": "{w}দা নালা থিংজিল্লে, নুমিৎ {d} নি তাপদা অনাবা ইশিং লম্বীদা চেল্লি।"}, "চানবিদুনা থুনা শেমদোকপিয়ু।"),
    "mr": ("Marathi", {"water": "{w} मध्ये {d} दिवसांपासून नळाला पाणी येत नाही, पिण्याचे पाणीही नाही.",
                       "garbage": "{w} मध्ये रस्त्याच्या कडेला {d} दिवसांपासून कचऱ्याचा ढीग पडला आहे, कोणी उचलायला आले नाही, खूप दुर्गंधी येते.",
                       "roads": "{w} च्या मुख्य रस्त्यावर मोठा खड्डा आहे, {d} दिवसांपासून दुचाकीस्वार पडत आहेत.",
                       "power": "{w} मध्ये {d} दिवसांपासून सारखी वीज जाते, रात्रभर दिवे नसतात.",
                       "drains": "{w} मध्ये गटार तुंबले आहे, {d} दिवसांपासून घाण पाणी रस्त्यावर वाहत आहे."}, "कृपया लवकर दुरुस्त करा."),
    "ne": ("Nepali", {"water": "{w}मा {d} दिनदेखि धारामा पानी आएको छैन, खाने पानी पनि छैन।",
                      "garbage": "{w}मा सडकको छेउमा {d} दिनदेखि फोहोरको थुप्रो छ, कोही उठाउन आएन, धेरै गन्हाउँछ।",
                      "roads": "{w}को मुख्य सडकमा ठूलो खाल्डो छ, {d} दिनदेखि बाइक चालकहरू लडिरहेका छन्।",
                      "power": "{w}मा {d} दिनदेखि बारम्बार बत्ती जान्छ, रातभरि बत्ती हुँदैन।",
                      "drains": "{w}मा ढल थुनिएको छ, {d} दिनदेखि फोहोर पानी सडकमा बगिरहेको छ।"}, "कृपया छिटो बनाइदिनुहोस्।"),
    "or": ("Odia", {"water": "{w}ରେ {d} ଦିନ ହେଲା ଟ୍ୟାପରେ ପାଣି ଆସୁନାହିଁ, ପିଇବା ପାଣି ମଧ୍ୟ ନାହିଁ।",
                    "garbage": "{w}ରେ ରାସ୍ତା କଡ଼ରେ {d} ଦିନ ହେଲା ଅଳିଆ ଗଦା ପଡ଼ିଛି, କେହି ଉଠାଇବାକୁ ଆସିନାହାନ୍ତି, ବହୁତ ଦୁର୍ଗନ୍ଧ।",
                    "roads": "{w}ର ମୁଖ୍ୟ ରାସ୍ତାରେ ବଡ଼ ଗାତ ଅଛି, {d} ଦିନ ହେଲା ବାଇକ ଚାଳକମାନେ ପଡ଼ୁଛନ୍ତି।",
                    "power": "{w}ରେ {d} ଦିନ ହେଲା ବାରମ୍ବାର ବିଜୁଳି ଚାଲିଯାଉଛି, ରାତିସାରା ଆଲୁଅ ନଥାଏ।",
                    "drains": "{w}ରେ ନାଳ ବନ୍ଦ ହୋଇଯାଇଛି, {d} ଦିନ ହେଲା ମଇଳା ପାଣି ରାସ୍ତାରେ ବହୁଛି।"}, "ଦୟାକରି ଶୀଘ୍ର ଠିକ୍ କରନ୍ତୁ।"),
    "pa": ("Punjabi", {"water": "{w} ਵਿੱਚ {d} ਦਿਨਾਂ ਤੋਂ ਟੂਟੀ ਵਿੱਚ ਪਾਣੀ ਨਹੀਂ ਆ ਰਿਹਾ, ਪੀਣ ਵਾਲਾ ਪਾਣੀ ਵੀ ਨਹੀਂ।",
                       "garbage": "{w} ਵਿੱਚ ਸੜਕ ਕਿਨਾਰੇ {d} ਦਿਨਾਂ ਤੋਂ ਕੂੜੇ ਦਾ ਢੇਰ ਪਿਆ ਹੈ, ਕੋਈ ਚੁੱਕਣ ਨਹੀਂ ਆਇਆ, ਬਹੁਤ ਬਦਬੂ ਹੈ।",
                       "roads": "{w} ਦੀ ਮੁੱਖ ਸੜਕ ਤੇ ਵੱਡਾ ਟੋਆ ਹੈ, {d} ਦਿਨਾਂ ਤੋਂ ਮੋਟਰਸਾਈਕਲ ਵਾਲੇ ਡਿੱਗ ਰਹੇ ਹਨ।",
                       "power": "{w} ਵਿੱਚ {d} ਦਿਨਾਂ ਤੋਂ ਵਾਰ-ਵਾਰ ਬਿਜਲੀ ਜਾ ਰਹੀ ਹੈ, ਸਾਰੀ ਰਾਤ ਬੱਤੀ ਨਹੀਂ ਰਹਿੰਦੀ।",
                       "drains": "{w} ਵਿੱਚ ਨਾਲੀ ਬੰਦ ਹੈ, {d} ਦਿਨਾਂ ਤੋਂ ਗੰਦਾ ਪਾਣੀ ਸੜਕ ਤੇ ਵਹਿ ਰਿਹਾ ਹੈ।"}, "ਕਿਰਪਾ ਕਰਕੇ ਜਲਦੀ ਠੀਕ ਕਰੋ।"),
    "sa": ("Sanskrit", {"water": "{w} क्षेत्रे {d} दिनेभ्यः नलिकायां जलं न आगच्छति, पेयजलम् अपि नास्ति।",
                        "garbage": "{w} क्षेत्रे मार्गपार्श्वे {d} दिनेभ्यः अवकरराशिः पतितः अस्ति, कोऽपि न अपनयति, महान् दुर्गन्धः।",
                        "roads": "{w} क्षेत्रस्य मुख्यमार्गे महान् गर्तः अस्ति, {d} दिनेभ्यः द्विचक्रिकाचालकाः पतन्ति।",
                        "power": "{w} क्षेत्रे {d} दिनेभ्यः पुनः पुनः विद्युत् गच्छति, सम्पूर्णरात्रौ दीपः न भवति।",
                        "drains": "{w} क्षेत्रे जलनिर्गममार्गः अवरुद्धः, {d} दिनेभ्यः मलिनजलं मार्गे प्रवहति।"}, "कृपया शीघ्रं समाधानं करोतु।"),
    "sat": ("Santali", {"water": "{w} ᱨᱮ {d} ᱢᱟᱦᱟᱸ ᱠᱷᱚᱱ ᱠᱚᱞ ᱨᱮ ᱫᱟᱜ ᱵᱟᱝ ᱦᱤᱡᱩᱜ ᱠᱟᱱᱟ, ᱧᱩ ᱫᱟᱜ ᱦᱚᱸ ᱵᱟᱹᱱᱩᱜᱼᱟ᱾",
                        "garbage": "{w} ᱨᱮ ᱥᱚᱲᱚᱠ ᱟᱲᱮ ᱨᱮ {d} ᱢᱟᱦᱟᱸ ᱠᱷᱚᱱ ᱡᱟᱹᱣᱞᱟᱹ ᱜᱟᱫᱟ ᱜᱤᱰᱤ ᱟᱠᱟᱱᱟ, ᱡᱟᱦᱟᱸᱭ ᱦᱚᱸ ᱵᱟᱝ ᱦᱤᱡᱩᱜ ᱠᱟᱱᱟ, ᱟᱹᱰᱤ ᱥᱮᱣᱟᱜ᱾",
                        "roads": "{w} ᱨᱮᱭᱟᱜ ᱢᱩᱬᱩᱛ ᱥᱚᱲᱚᱠ ᱨᱮ ᱢᱟᱨᱟᱝ ᱜᱟᱲᱦᱟ ᱢᱮᱱᱟᱜᱼᱟ, {d} ᱢᱟᱦᱟᱸ ᱠᱷᱚᱱ ᱵᱟᱭᱤᱠ ᱪᱟᱞᱟᱣᱤᱭᱟᱹ ᱧᱩᱨ ᱠᱟᱱᱟᱭ᱾",
                        "power": "{w} ᱨᱮ {d} ᱢᱟᱦᱟᱸ ᱠᱷᱚᱱ ᱥᱟᱵᱮᱫ ᱵᱤᱡᱞᱤ ᱪᱟᱞᱟᱜ ᱠᱟᱱᱟ, ᱥᱮᱛᱟᱜ ᱦᱟᱹᱵᱤᱡ ᱢᱟᱨᱥᱟᱞ ᱵᱟᱹᱱᱩᱜᱼᱟ᱾",
                        "drains": "{w} ᱨᱮ ᱱᱟᱞᱟ ᱵᱚᱸᱫᱚ ᱟᱠᱟᱱᱟ, {d} ᱢᱟᱦᱟᱸ ᱠᱷᱚᱱ ᱵᱷᱟᱜᱟ ᱫᱟᱜ ᱥᱚᱲᱚᱠ ᱨᱮ ᱞᱤᱫᱩᱜ ᱠᱟᱱᱟ᱾"}, "ᱫᱟᱭᱟ ᱠᱟᱛᱮ ᱞᱚᱜᱚᱱ ᱵᱮᱥ ᱢᱮ᱾"),
    "sd": ("Sindhi", {"water": "{w} ۾ {d} ڏينهن کان نل ۾ پاڻي نه ٿو اچي، پيئڻ جو پاڻي به ناهي.",
                      "garbage": "{w} ۾ رستي جي ڪناري تي {d} ڏينهن کان ڪچري جو ڍير پيو آهي، ڪو به کڻڻ نه آيو، ڏاڍي بدبو آهي.",
                      "roads": "{w} جي مکيه رستي تي وڏو کڏو آهي، {d} ڏينهن کان موٽرسائيڪل وارا ڪري رهيا آهن.",
                      "power": "{w} ۾ {d} ڏينهن کان بار بار بجلي وڃي ٿي، سڄي رات بتي نه ٿي رهي.",
                      "drains": "{w} ۾ نالي بند آهي، {d} ڏينهن کان گندو پاڻي رستي تي وهي رهيو آهي."}, "مهرباني ڪري جلدي ٺيڪ ڪريو."),
    "ta": ("Tamil", {"water": "{w}ல் {d} நாட்களாக குழாயில் தண்ணீர் வரவில்லை, குடிநீரும் இல்லை.",
                     "garbage": "{w}ல் சாலையோரம் {d} நாட்களாக குப்பைக் குவியல் கிடக்கிறது, யாரும் எடுக்க வரவில்லை, மிகவும் துர்நாற்றம்.",
                     "roads": "{w} பிரதான சாலையில் பெரிய பள்ளம் உள்ளது, {d} நாட்களாக பைக் ஓட்டுநர்கள் விழுகிறார்கள்.",
                     "power": "{w}ல் {d} நாட்களாக அடிக்கடி மின்சாரம் போகிறது, இரவு முழுவதும் விளக்கு இல்லை.",
                     "drains": "{w}ல் சாக்கடை அடைத்துள்ளது, {d} நாட்களாக கழிவுநீர் சாலையில் ஓடுகிறது."}, "தயவுசெய்து விரைவில் சரிசெய்யுங்கள்."),
    "te": ("Telugu", {"water": "{w}లో {d} రోజులుగా కుళాయిలో నీళ్లు రావడం లేదు, తాగునీరు కూడా లేదు.",
                      "garbage": "{w}లో రోడ్డు పక్కన {d} రోజులుగా చెత్త కుప్ప పడి ఉంది, ఎవరూ తీసుకెళ్లలేదు, చాలా దుర్వాసన.",
                      "roads": "{w} ప్రధాన రహదారిపై పెద్ద గుంత ఉంది, {d} రోజులుగా బైక్ నడిపేవాళ్లు పడిపోతున్నారు.",
                      "power": "{w}లో {d} రోజులుగా మాటిమాటికీ కరెంట్ పోతోంది, రాత్రంతా లైట్ ఉండటం లేదు.",
                      "drains": "{w}లో మురుగు కాలువ మూసుకుపోయింది, {d} రోజులుగా మురికి నీరు రోడ్డుపై ప్రవహిస్తోంది."}, "దయచేసి త్వరగా సరిచేయండి."),
    "ur": ("Urdu", {"water": "{w} میں {d} دن سے نل میں پانی نہیں آ رہا، پینے کا پانی بھی نہیں ہے۔",
                    "garbage": "{w} میں سڑک کے کنارے {d} دن سے کچرے کا ڈھیر پڑا ہے، کوئی اٹھانے نہیں آیا، بہت بدبو ہے۔",
                    "roads": "{w} کی مین سڑک پر بڑا گڑھا ہے، {d} دن سے بائیک والے گر رہے ہیں۔",
                    "power": "{w} میں {d} دن سے بار بار بجلی جا رہی ہے، ساری رات بتی نہیں رہتی۔",
                    "drains": "{w} میں نالی بند ہے، {d} دن سے گندا پانی سڑک پر بہہ رہا ہے۔"}, "براہ کرم جلدی ٹھیک کریں۔"),
}


def complaints():
    """The 400 texts: 18 or 19 per language, each language over all 5 problems and their wards. No repeats."""
    out, problems = [], list(PROBLEMS)
    for li, (code, (name, templates, polite)) in enumerate(LANGUAGES.items()):
        count = 19 if li < 400 - 18 * len(LANGUAGES) else 18
        for k in range(count):
            problem = problems[(k + li) % 5]
            wards = WARDS[problem]
            ward = wards[(k // 5 + li) % len(wards)]
            days = 2 + (3 * k + li) % 8
            text = templates[problem].format(w=ward, d=days) + (" " + polite if (k // 5 + li) % 2 else "")
            out.append({"language": name, "code": code, "problem": problem, "ward": ward, "text": text})
    assert len(out) == 400 and len({c["text"] for c in out}) == 400
    return out


def purity(vectors, labels, k=10, flat=False):
    """Share of each point's k nearest neighbours with the same label: by cosine, or by distance on the flat picture."""
    sims = -((vectors[:, None, :] - vectors[None, :, :]) ** 2).sum(-1) if flat else vectors @ vectors.T
    np.fill_diagonal(sims, -np.inf)
    near = np.argsort(-sims, axis=1)[:, :k]
    labels = np.asarray(labels)
    return float((labels[near] == labels[:, None]).mean())


def tsne(x, dims=2, perplexity=30.0, steps=750, seed=0):
    """A small exact t-SNE in numpy (van der Maaten 2008), enough for 400 points. Deterministic for a given seed."""
    n = len(x)
    d = np.sum(x * x, 1)
    d = np.maximum(d[:, None] + d[None, :] - 2 * x @ x.T, 0)
    p = np.zeros((n, n))
    target = np.log(perplexity)
    for i in range(n):  # binary search for each point's bandwidth
        lo, hi, beta = 0.0, np.inf, 1.0
        di = np.delete(d[i], i)
        for _ in range(60):
            w = np.exp(-di * beta)
            s = w.sum() or 1e-12
            h = np.log(s) + beta * (di * w).sum() / s
            if abs(h - target) < 1e-5:
                break
            if h > target:
                lo = beta
                beta = beta * 2 if hi == np.inf else (beta + hi) / 2
            else:
                hi = beta
                beta = (beta + lo) / 2
        p[i, np.arange(n) != i] = w / s
    p = (p + p.T) / (2 * n)
    p = np.maximum(p, 1e-12)
    rng = np.random.default_rng(seed)
    y = rng.normal(0, 1e-4, (n, dims))
    gains, update = np.ones_like(y), np.zeros_like(y)
    for step in range(steps):
        exaggeration = 12 if step < 100 else 1
        sy = np.sum(y * y, 1)
        num = 1 / (1 + np.maximum(sy[:, None] + sy[None, :] - 2 * y @ y.T, 0))
        np.fill_diagonal(num, 0)
        q = np.maximum(num / num.sum(), 1e-12)
        pq = (exaggeration * p - q) * num
        grad = 4 * ((np.diag(pq.sum(1)) - pq) @ y)
        momentum = 0.5 if step < 250 else 0.8
        gains = np.where(np.sign(grad) != np.sign(update), gains + 0.2, gains * 0.8).clip(0.01)
        update = momentum * update - 200 * gains * grad
        y = y + update
        y -= y.mean(0)
    return y


def rings(points):
    """One ring per (problem, ward): the centre and spread of that ward's dots, from the ward field."""
    groups = {}
    for p in points:
        groups.setdefault((p["problem"], p["ward"]), []).append((p["x"], p["y"]))
    out = []
    for (problem, ward), xy in sorted(groups.items()):
        xy = np.asarray(xy)
        centre = xy.mean(0)
        radius = float(np.percentile(np.sqrt(((xy - centre) ** 2).sum(1)), 85)) + 0.012  # most of the ward's dots; a stray one stays outside
        out.append({"problem": problem, "ward": ward, "x": round(float(centre[0]), 4), "y": round(float(centre[1]), 4),
                    "r": round(radius, 4), "n": len(xy)})
    return out


def main():
    from onecard import db
    from onecard.embed import embed
    db.init()
    items = complaints()
    vectors = embed([c["text"] for c in items], "example map")
    by_problem, by_language = purity(vectors, [c["problem"] for c in items]), purity(vectors, [c["language"] for c in items])
    print(f"Nearest 10 neighbours with the same problem: {by_problem:.0%}; with the same language: {by_language:.0%}")
    flat = tsne(vectors - vectors.mean(0))
    flat = (flat - flat.min(0)) / np.ptp(flat, 0)
    points = [{**c, "x": round(float(x), 4), "y": round(float(y), 4)} for c, (x, y) in zip(items, flat)]
    print(f"On the flat picture: same problem {purity(flat, [c['problem'] for c in items], flat=True):.0%}, "
          f"same language {purity(flat, [c['language'] for c in items], flat=True):.0%}")
    OUT.write_text(json.dumps({"label": LABEL, "problems": PROBLEMS, "purity": {"problem": round(by_problem, 3), "language": round(by_language, 3)},
                               "points": points, "rings": rings(points)}, ensure_ascii=False, indent=0) + "\n")
    print(f"Saved {len(points)} points and {len(rings(points))} ward rings to {OUT}")


if __name__ == "__main__":
    main()
