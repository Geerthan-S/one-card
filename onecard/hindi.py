"""Turns Hindi typed in English letters into Hindi script with a fixed word list and spelling rules. No model.

Param 2 matches "kachra nahi utha" far better as कचरा नहीं उठा. The list was written by an AI tool (Claude) and no
native speaker has checked it.
"""
import re

from onecard.tamil import ENGLISH

_LIST = """
nahi नहीं nahin नहीं nhi नहीं nahee नहीं hai है h है hain हैं he है hy है tha था thi थी the_ थे ho हो hona होना hota होता hoti होती hote होते
hua हुआ hui हुई hue हुए hogaya हो_गया gaya गया gya गया gayi गई gai गई gaye गए raha रहा rha रहा rahi रही rhi रही rahe रहे rhe रहे
se से ka का ki की ke के ko को ne ने mein में mai में mei में me_ में par पर pe पे tak तक aur और ya या bhi भी hi ही ye ये yeh यह wo वो woh वह
kya क्या kyu क्यों kyun क्यों kab कब kaise कैसे kahan कहाँ koi कोई kuch कुछ kuchh कुछ sab सब bahut बहुत bahot बहुत bohot बहुत zyada ज्यादा jyada ज्यादा
hum हम hamara हमारा hamari हमारी hamare हमारे humara हमारा humari हमारी humare हमारे mera मेरा meri मेरी mere मेरे aap आप apna अपना apne अपने
yahan यहाँ yaha यहाँ wahan वहाँ waha वहाँ idhar इधर udhar उधर andar अंदर bahar बाहर paas पास pas पास saamne सामने samne सामने upar ऊपर niche नीचे neeche नीचे
aaj आज kal कल parso परसों abhi अभी raat रात rat_ रात din दिन dino दिनों dinon दिनों subah सुबह shaam शाम sham शाम hafta हफ्ता hafte हफ्ते mahina महीना mahine महीने saal साल
roz रोज roj रोज rojana रोजाना baar बार bar_ बार phir फिर fir_ फिर ek एक do_ दो teen तीन tin_ तीन char चार chaar चार paanch पाँच panch पाँच das दस
kachra कचरा kachara कचरा kachda कचरा kachre कचरे kuda कूड़ा kooda कूड़ा gandagi गंदगी ganda गंदा gandi गंदी gande गंदे badbu बदबू badboo बदबू safai सफाई saaf साफ
utha उठा uthaya उठाया uthta उठता uthaane उठाने uthane उठाने uthao उठाओ jama जमा dher ढेर jalana जलाना jala जला jalti जलती jalta जलता jal_ जल phenk फेंक phek फेंक
pani पानी paani पानी pine पीने peene पीने nal नल nali नाली naali नाली nala नाला naala नाला nale नाले naale नाले gutter गटर tanki टंकी tanker टैंकर boond बूंद
aata आता aati आती aate आते aa आ aya आया aaya आया aayi आई aai आई ata आता ati आती band बंद bandh बंद bharna भरना bhar भर bhara भरा beh बह bah बह behta बहता toot टूट tut टूट
toota टूटा tuta टूटा tooti टूटी tuti टूटी toote टूटे tute टूटे khula खुला khuli खुली khule खुले kharab खराब kharaab खराब
bijli बिजली bijlee बिजली light_ लाइट batti बत्ती battiyan बत्तियाँ andhera अंधेरा andhere अंधेरे taar तार tar_ तार khamba खंभा khambha खंभा khambe खंभे current_ करंट nanga नंगा gira गिरा giri गिरी gir गिर
sadak सड़क sadke सड़कें sadkein सड़कें sarak सड़क rasta रास्ता raasta रास्ता raste रास्ते raaste रास्ते gali गली galli गली gaddha गड्ढा gadda गड्ढा gadha गड्ढा gaddhe गड्ढे gadde गड्ढे gadhe गड्ढे khada खड़ा khadi खड़ी
bada बड़ा badi बड़ी bade बड़े bara बड़ा chota छोटा choti छोटी patthar पत्थर footpath_ फुटपाथ
kutta कुत्ता kutte कुत्ते kutto कुत्तों kutton कुत्तों awara आवारा aawara आवारा kaat काट kat काट kata काटा katte काटते bhonkte भौंकते bhaunkte भौंकते gaay गाय gai_ गाय bandar बंदर suar सूअर janwar जानवर
machhar मच्छर machar मच्छर macchar मच्छर machchar मच्छर dengue डेंगू malaria मलेरिया bimari बीमारी beemari बीमारी beemar बीमार bimar बीमार chuha चूहा chuhe चूहे
shor शोर awaaz आवाज awaz आवाज awaj आवाज tez तेज gaana गाना gana गाना dhuan धुआँ dhua धुआँ dhool धूल dhul धूल
ped पेड़ per_ पेड़ pedh पेड़ talab तालाब jheel झील bagicha बगीचा shauchalay शौचालय sauchalay शौचालय peshab पेशाब
baccha बच्चा bacche बच्चे bachche बच्चे bache बच्चे bachhe बच्चे bachcho बच्चों log लोग logo लोगों logon लोगों aurat औरत aadmi आदमी buzurg बुजुर्ग ghar घर gharo घरों mohalla मोहल्ला mohalle मोहल्ले ilaka इलाका ilaake इलाके ilake इलाके shahar शहर
pareshan परेशान pareshani परेशानी pareshaan परेशान dikkat दिक्कत samasya समस्या shikayat शिकायत khatra खतरा khatarnak खतरनाक dar डर darr डर chot चोट ghayal घायल hadsa हादसा hadse हादसे durghatna दुर्घटना aag आग lagi लगी laga लगा lag लग
karo करो kare करें karen करें karein करें kar कर kijiye कीजिए kijiye_ कीजिए karna करना karta करता karte करते karti करती kiya किया diya दिया dijiye दीजिए dena देना de_ दे jaldi जल्दी turant तुरंत kripya कृपया krupya कृपया
thik ठीक theek ठीक sahi सही chahiye चाहिए chahie चाहिए sakta सकता sakte सकते sakti सकती jata जाता jaata जाता jate जाते jaate जाते jati जाती jaati जाती jaa जा ja जा jaye जाए jaaye जाए wala वाला wale वाले wali वाली liye लिए bina बिना lekin लेकिन
nagar नगर nigam निगम sunta सुनता sunte सुनते sunwai सुनवाई bola बोला kaha कहा aage आगे piche पीछे peeche पीछे pura पूरा poora पूरा puri पूरी poori पूरी itna इतना itni इतनी rehta रहता rehte रहते rahta रहता rahte रहते chal चल chalna चलना chalte चलते
"""
_pairs = _LIST.split()
# A trailing _ marks a spelling that is also an English word: used only once the text is known to be Hindi.
WORDS = {k.rstrip("_"): v.replace("_", " ") for k, v in zip(_pairs[::2], _pairs[1::2])}
SURE = {k for k in _pairs[::2] if not k.endswith("_") and len(k) > 2 and k not in ENGLISH
        and k not in {"hue", "gai", "mai", "kar", "gaya", "pas", "ped", "nale", "gana", "log", "kat", "chal", "wale", "bade"}} | {"hai", "nahi", "se", "ki", "ka", "ke", "ko"}
STRONG = {"nahi", "nahin", "nhi", "hai", "hain", "kachra", "kachara", "pani", "paani", "bijli", "sadak", "gaddha", "gaddhe", "kutte", "machhar", "macchar",
          "raha", "rahi", "rahe", "hamare", "hamari", "hamara", "gali", "nali", "naali", "batti", "utha", "awara", "shor", "gandagi"}
PLAIN_ENGLISH = {"the", "is", "are", "of", "and", "for", "with", "this", "there", "they", "in", "was", "have", "has", "not", "we", "our"}
CONSONANTS = {"chh": "छ", "kh": "ख", "gh": "घ", "ch": "च", "jh": "झ", "th": "थ", "dh": "ध", "ph": "फ", "bh": "भ", "sh": "श", "k": "क", "g": "ग",
              "c": "क", "q": "क", "j": "ज", "t": "त", "d": "द", "n": "न", "p": "प", "f": "फ", "b": "ब", "m": "म", "y": "य", "r": "र", "l": "ल",
              "v": "व", "w": "व", "s": "स", "h": "ह", "z": "ज", "x": "क्स"}
SIGNS = {"aa": "ा", "ai": "ै", "au": "ौ", "ee": "ी", "ii": "ी", "oo": "ू", "uu": "ू", "a": "", "i": "ि", "u": "ु", "e": "े", "o": "ो"}
LETTERS = {"aa": "आ", "ai": "ऐ", "au": "औ", "ee": "ई", "ii": "ई", "oo": "ऊ", "uu": "ऊ", "a": "अ", "i": "इ", "u": "उ", "e": "ए", "o": "ओ"}
PIECE = re.compile("|".join(sorted([*CONSONANTS, *SIGNS], key=len, reverse=True)))


def looks_hindi(text):
    """Two everyday Hindi words, one of them unmistakable, in text with no other script."""
    words = re.findall(r"[a-z]+", text.lower()) if text.isascii() else []
    return sum(w in SURE for w in words) >= 2 and any(w in STRONG for w in words) and sum(w in PLAIN_ENGLISH for w in words) < 3


def _spell(word):
    out, after = "", False
    pieces = PIECE.findall(word)
    for i, p in enumerate(pieces):
        if p in SIGNS:
            last = i == len(pieces) - 1
            out += ({"a": "ा", "i": "ी", "u": "ू"}.get(p, SIGNS[p]) if last else SIGNS[p]) if after else LETTERS[p]
            after = False
        else:
            out += CONSONANTS[p]
            after = True
    return out


def to_hindi(text, keep=frozenset()):
    """keep: lower-case words (place names) left as they are."""
    def word(m):
        w = m[0].lower()
        if w in keep or m[0].isupper() and len(w) > 1:  # BBMP, FIR
            return m[0]
        if w == "main":  # "gali main" is में; "main road" is English
            return m[0] if re.match(r"\s+(?:road|cross|gate|street|line|power|bus|door|market)\b", text[m.end():], re.I) else "में"
        return WORDS.get(w) or (m[0] if w in ENGLISH or m[0][0].isupper() else _spell(w))
    return re.sub(r"[A-Za-z]+", word, text)
