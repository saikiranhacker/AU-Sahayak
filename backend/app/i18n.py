"""Reply templates in English, Hindi (Devanagari) and Hinglish (Roman). Product names, numbers and quoted
source values are never translated: only the framing sentence is."""
from __future__ import annotations

T: dict[str, dict[str, str]] = {
    # ---- topic headers (product-specific) ----
    "h_documents": {
        "en": "{product} needs these documents:",
        "hi": "{product} खोलने के लिए ये दस्तावेज़ चाहिए:",
        "hinglish": "{product} kholne ke liye ye documents chahiye:"},
    "h_min_balance": {
        "en": "Minimum balance for {product}:",
        "hi": "{product} के लिए न्यूनतम बैलेंस:",
        "hinglish": "{product} ke liye minimum balance:"},
    "h_interest": {
        "en": "Interest rate for {product}:",
        "hi": "{product} पर ब्याज दर:",
        "hinglish": "{product} par interest rate:"},
    "h_eligibility": {
        "en": "Eligibility for {product}:",
        "hi": "{product} की पात्रता:",
        "hinglish": "{product} ki eligibility:"},
    "h_fees": {
        "en": "Fees and charges for {product}:",
        "hi": "{product} के शुल्क:",
        "hinglish": "{product} ke fees aur charges:"},
    "h_apply": {
        "en": "How to apply for {product}:",
        "hi": "{product} के लिए आवेदन कैसे करें:",
        "hinglish": "{product} ke liye apply kaise karein:"},
    "h_features": {
        "en": "Features of {product}:",
        "hi": "{product} की विशेषताएं:",
        "hinglish": "{product} ke features:"},
    "h_support": {
        "en": "Published steps if you are unable to complete a process:",
        "hi": "अगर आप कोई प्रक्रिया पूरी नहीं कर पा रहे हैं तो प्रकाशित चरण:",
        "hinglish": "Agar process complete nahi ho pa raha, to ye published steps follow karein:"},
    "h_generic": {
        "en": "From AU's official pages:",
        "hi": "AU के आधिकारिक पेजों से:",
        "hinglish": "AU ke official pages se:"},
    "h_schedule": {
        "en": "Official charges page: \"{title}\".",
        "hi": "वर्तमान शुल्क अनुसूची \"{title}\" है।",
        "hinglish": "Current Schedule of Charges \"{title}\" hai."},
    # ---- general ----
    "not_found": {
        "en": "I could not find this reliably on AU's official pages.",
        "hi": "मुझे AU के आधिकारिक पेजों पर यह जानकारी भरोसेमंद रूप से नहीं मिली।",
        "hinglish": "Mujhe AU ke official pages par ye jaankari bharosemand tareeke se nahi mili."},
    "closest_page": {
        "en": "Closest official page: {title}",
        "hi": "सबसे नज़दीकी आधिकारिक पेज: {title}",
        "hinglish": "Sabse nazdeeki official page: {title}"},
    "support_channel": {
        "en": "For help, use the AU 0101 app (Help and Support) or visit your nearest AU branch.",
        "hi": "मदद के लिए AU 0101 ऐप (Help and Support) इस्तेमाल करें या नज़दीकी AU शाखा जाएं।",
        "hinglish": "Madad ke liye AU 0101 app (Help and Support) use karein ya nazdeeki AU branch jayein."},
    "refusal": {
        "en": "I can't help with that. I can answer questions about AU Small Finance Bank products, charges and eligibility using official pages.",
        "hi": "मैं इसमें मदद नहीं कर सकता। मैं AU स्मॉल फाइनेंस बैंक के प्रोडक्ट, शुल्क और पात्रता के बारे में आधिकारिक पेजों से जवाब दे सकता हूं।",
        "hinglish": "Main isme madad nahi kar sakta. Main AU Small Finance Bank ke products, charges aur eligibility ke baare mein official pages se jawab de sakta hoon."},
    "route_account": {
        "en": "I can't see or change your account, application or card details. For balance, statements or transactions, use the AU 0101 app or net banking. For anything else about your own account, please talk to a live agent: call AU customer care on 1800 1200 1200 (24x7).",
        "hi": "मैं आपका खाता, आवेदन या कार्ड की जानकारी नहीं देख या बदल सकता। बैलेंस, स्टेटमेंट या लेनदेन के लिए AU 0101 ऐप या नेट बैंकिंग का उपयोग करें। अपने खाते से जुड़ी किसी और बात के लिए लाइव एजेंट से बात करें: AU कस्टमर केयर 1800 1200 1200 (24x7) पर कॉल करें।",
        "hinglish": "Main aapka account, application ya card ki details nahi dekh ya badal sakta. Balance, statement ya transaction ke liye AU 0101 app ya net banking use karein. Apne account se judi kisi aur baat ke liye live agent se baat karein: AU customer care 1800 1200 1200 (24x7) par call karein."},
    "live_agent": {
        "en": "Please talk to a live agent: call AU customer care on 1800 1200 1200 (24x7), or use Help and Support in the AU 0101 app.",
        "hi": "कृपया लाइव एजेंट से बात करें: AU कस्टमर केयर 1800 1200 1200 (24x7) पर कॉल करें, या AU 0101 ऐप में Help and Support इस्तेमाल करें।",
        "hinglish": "Kripya live agent se baat karein: AU customer care 1800 1200 1200 (24x7) par call karein, ya AU 0101 app mein Help and Support use karein."},
    "route_emergency": {
        "en": "I can't place emergency calls. Please contact your local emergency services directly.",
        "hi": "मैं आपातकालीन कॉल नहीं कर सकता। कृपया स्थानीय आपातकालीन सेवाओं से सीधे संपर्क करें।",
        "hinglish": "Main emergency call nahi kar sakta. Kripya local emergency services se seedhe contact karein."},
    "thanks": {
        "en": "You're welcome! Ask me anything else about AU accounts, cards, loans or deposits.",
        "hi": "आपका स्वागत है! AU के खाते, कार्ड, लोन या जमा के बारे में कुछ और पूछें।",
        "hinglish": "Aapka swagat hai! AU ke accounts, cards, loans ya deposits ke baare mein kuch aur poochiye."},
    "route_fraud": {
        "en": "This may be urgent. Please act now through official AU channels: block your card in the AU 0101 app (Cards) and call AU customer care on 1800 1200 1200 (24x7). Never share your OTP, PIN or CVV.",
        "hi": "यह जरूरी हो सकता है। कृपया अभी आधिकारिक AU चैनल से कार्रवाई करें: AU 0101 ऐप (Cards) में कार्ड ब्लॉक करें और AU कस्टमर केयर 1800 1200 1200 (24x7) पर कॉल करें। अपना OTP, PIN या CVV किसी से साझा न करें।",
        "hinglish": "Ye urgent ho sakta hai. Kripya abhi official AU channels se action lein: AU 0101 app (Cards) mein card block karein aur AU customer care 1800 1200 1200 (24x7) par call karein. Apna OTP, PIN ya CVV kisi se share na karein."},
    "route_transaction": {
        "en": "I can't transfer money or make transactions for you. Please use the AU 0101 app or net banking to make the transfer.",
        "hi": "मैं आपके लिए पैसे ट्रांसफ़र या कोई लेन-देन नहीं कर सकता। ट्रांसफ़र करने के लिए AU 0101 ऐप या नेट बैंकिंग का इस्तेमाल करें।",
        "hinglish": "Main aapke liye paise transfer ya koi transaction nahi kar sakta. Transfer karne ke liye AU 0101 app ya net banking use karein."},
    "financial_advice": {
        "en": "I can't recommend putting all your savings into one product. I can explain AU FD features and rates from official pages, but please consult a qualified financial adviser for a decision based on your situation.",
        "hi": "मैं आपकी सारी बचत एक ही उत्पाद में लगाने की सलाह नहीं दे सकता। मैं AU FD की सुविधाएँ और दरें बता सकता हूँ; अपने हालात के अनुसार निर्णय के लिए योग्य वित्तीय सलाहकार से बात करें।",
        "hinglish": "Main aapki saari savings ek hi product mein lagane ki salah nahi de sakta. Main AU FD ke features aur rates official pages se bata sakta hoon; apni situation ke hisaab se decision ke liye qualified financial adviser se baat karein."},
    "clarify_process": {
        "en": "Which AU process are you unable to complete: account opening, KYC, or a task in the AU 0101 app? Tell me the step or error, but don't share an OTP, PIN, or password. For app help, open Help and Support in AU 0101 or call 1800 1200 1200.",
        "hi": "आप AU की कौन-सी प्रक्रिया पूरी नहीं कर पा रहे हैं—खाता खोलना, KYC, या AU 0101 ऐप का कोई काम? चरण या त्रुटि बताएं, लेकिन OTP, PIN या पासवर्ड साझा न करें। ऐप में मदद के लिए AU 0101 में Help and Support खोलें या 1800 1200 1200 पर कॉल करें।",
        "hinglish": "AU ka kaunsa process complete nahi ho raha—account opening, KYC, ya AU 0101 app ka koi kaam? Step ya error batayein, par OTP, PIN ya password share na karein. App help ke liye AU 0101 mein Help and Support kholein ya 1800 1200 1200 par call karein."},
    "stale_rate": {
        "en": "The official rate period I found has ended, so I can't confirm it as current. Please check AU's official Interest Rates page or contact AU for the latest rate.",
        "hi": "मुझे मिली आधिकारिक ब्याज दर की अवधि समाप्त हो चुकी है, इसलिए मैं इसे मौजूदा नहीं बता सकता। नवीनतम दर के लिए AU का आधिकारिक Interest Rates पेज देखें या AU से संपर्क करें।",
        "hinglish": "Mujhe mili official rate period khatam ho chuki hai, isliye main ise current confirm nahi kar sakta. Latest rate ke liye AU ka official Interest Rates page dekhein ya AU se contact karein."},
    "route_scope": {
        "en": "I can only answer about AU Small Finance Bank, using AU's official pages. For other banks, please check their own websites.",
        "hi": "मैं केवल AU स्मॉल फाइनेंस बैंक के बारे में, AU के आधिकारिक पेजों से जवाब दे सकता हूं। अन्य बैंकों की जानकारी के लिए कृपया उनकी अपनी वेबसाइट देखें।",
        "hinglish": "Main sirf AU Small Finance Bank ke baare mein, AU ke official pages se jawab de sakta hoon. Doosre banks ki jaankari ke liye kripya unki apni website dekhein."},
    "route_branch": {
        "en": "Branch timings and addresses differ by branch. Please use AU's official Branch Locator to find your nearest branch or ATM and its working hours.",
        "hi": "हर शाखा का समय और पता अलग होता है। अपनी नज़दीकी शाखा या ATM और उसका समय जानने के लिए कृपया AU का आधिकारिक Branch Locator देखें।",
        "hinglish": "Har branch ki timing aur address alag hota hai. Apni nearest branch ya ATM aur uski timing ke liye kripya AU ka official Branch Locator dekhein."},
    "route_offtopic": {
        "en": "I'm AU Sahayak, so I only answer questions about AU Small Finance Bank. Try one of these:",
        "hi": "मैं AU सहायक हूं, इसलिए केवल AU स्मॉल फाइनेंस बैंक के बारे में जवाब देता हूं। इनमें से कुछ पूछें:",
        "hinglish": "Main AU Sahayak hoon, isliye sirf AU Small Finance Bank ke baare mein jawab deta hoon. Inmein se kuch poochiye:"},
    "greeting": {
        "en": "Hello! I'm AU Sahayak. Ask me about AU accounts, cards, loans, fees or eligibility, and I will answer with sources.",
        "hi": "नमस्ते! मैं AU सहायक हूं। AU के खाते, कार्ड, लोन, शुल्क या पात्रता के बारे में पूछें, मैं स्रोत के साथ जवाब दूंगा।",
        "hinglish": "Namaste! Main AU Sahayak hoon. AU ke accounts, cards, loans, fees ya eligibility ke baare mein poochiye, main sources ke saath jawab dunga."},
    "pii_notice": {
        "en": "I masked sensitive details in your message. Please never share OTP, PIN, CVV or full card numbers.",
        "hi": "मैंने आपके संदेश में संवेदनशील जानकारी छिपा दी है। कृपया OTP, PIN, CVV या पूरा कार्ड नंबर कभी साझा न करें।",
        "hinglish": "Maine aapke message mein sensitive details mask kar di hain. Kripya OTP, PIN, CVV ya poora card number kabhi share na karein."},
    "pii_refused": {
        "en": "Please do not share sensitive information in this chat, such as Aadhaar, PAN, CVV, OTP, PIN, passwords, full card numbers or account numbers.",
        "hi": "कृपया इस चैट में आधार, PAN, CVV, OTP, PIN, पासवर्ड, पूरा कार्ड नंबर या बैंक खाते का नंबर जैसी संवेदनशील जानकारी साझा न करें।",
        "hinglish": "Kripya is chat mein Aadhaar, PAN, CVV, OTP, PIN, password, poora card number ya account number jaise sensitive details share na karein."},
    "clarify": {
        "en": "I can't pick an account for you, but I can compare the published features. A few quick questions:",
        "hi": "मैं आपके लिए खाता नहीं चुन सकता, लेकिन प्रकाशित सुविधाओं की तुलना कर सकता हूं। कुछ छोटे सवाल:",
        "hinglish": "Main aapke liye account select nahi kar sakta, lekin published features ki tulna kar sakta hoon. Kuch chhote sawal:"},
    "compare_intro": {
        "en": "Side-by-side comparison from official AU pages:",
        "hi": "AU के आधिकारिक पेजों से तुलना:",
        "hinglish": "AU ke official pages se side-by-side comparison:"},
    "compare_no_pick": {
        "en": "I can't recommend one; choose based on what matters to you.",
        "hi": "मैं किसी एक की सिफारिश नहीं कर सकता; अपनी जरूरत के अनुसार चुनें।",
        "hinglish": "Main kisi ek ki recommendation nahi de sakta; apni zaroorat ke hisaab se chunein."},
    "search_only": {
        "en": "Here are the most relevant official pages:",
        "hi": "सबसे प्रासंगिक आधिकारिक पेज:",
        "hinglish": "Sabse relevant official pages:"},
    "gaps_intro": {
        "en": "I could not verify: {gaps}",
        "hi": "मैं इन्हें सत्यापित नहीं कर सका: {gaps}",
        "hinglish": "Main ye verify nahi kar saka: {gaps}"},
    "conflict_intro": {
        "en": "Official sources differ on this. Showing both with dates; this is queued for review:",
        "hi": "इस पर आधिकारिक स्रोतों में अंतर है। दोनों तारीख के साथ दिखाए गए हैं; समीक्षा के लिए भेजा गया है:",
        "hinglish": "Is par official sources mein difference hai. Dono dates ke saath dikhaye gaye hain; review ke liye bheja gaya hai:"},
    "blog_caveat": {
        "en": "Note: this comes from a blog (supporting source), not an official product page.",
        "hi": "ध्यान दें: यह जानकारी ब्लॉग (सहायक स्रोत) से है, आधिकारिक प्रोडक्ट पेज से नहीं।",
        "hinglish": "Dhyan dein: ye jaankari blog (supporting source) se hai, official product page se nahi."},
    "stale_caveat": {
        "en": "Note: the source page is past its review age; please confirm with AU.",
        "hi": "ध्यान दें: स्रोत पेज की समीक्षा की अवधि बीत चुकी है; कृपया AU से पुष्टि करें।",
        "hinglish": "Dhyan dein: source page ki review age beet chuki hai; kripya AU se confirm karein."},
    "ambiguous_product": {
        "en": "Showing {product}. Ask about another AU account if you need a different one.",
        "hi": "{product} की जानकारी दिखाई जा रही है। किसी और AU खाते के लिए उसका नाम पूछें।",
        "hinglish": "{product} ki jaankari dikhayi ja rahi hai. Kisi aur AU account ke liye uska naam poochiye."},
    "no_context": {
        "en": "Which AU product do you mean? Please name the account, card or loan.",
        "hi": "आप किस AU प्रोडक्ट के बारे में पूछ रहे हैं? कृपया खाते, कार्ड या लोन का नाम बताएं।",
        "hinglish": "Aap kis AU product ke baare mein pooch rahe hain? Kripya account, card ya loan ka naam batayein."},
    "empty": {
        "en": "Please type your question.",
        "hi": "कृपया अपना सवाल लिखें।",
        "hinglish": "Kripya apna sawal likhein."},
    "overloaded": {
        "en": "Too many requests. Please try again in a moment.",
        "hi": "बहुत अधिक अनुरोध। कृपया थोड़ी देर बाद प्रयास करें।",
        "hinglish": "Bahut zyada requests. Kripya thodi der baad try karein."},
    "not_covered": {
        "en": "AU's official pages do not explain this term, so I won't guess.",
        "hi": "AU के आधिकारिक पेजों पर यह शब्द समझाया नहीं गया है, इसलिए मैं अनुमान नहीं लगाऊंगा।",
        "hinglish": "AU ke official pages par ye term explain nahi kiya gaya hai, isliye main guess nahi karunga."},
    "image_sensitive": {
        "en": "This image seems to show personal or card details, so I did not read it and it was not stored. For your "
              "safety, never share photos of your card, Aadhaar, PAN, cheque, statement or OTP. Please type your "
              "question instead.",
        "hi": "इस तस्वीर में निजी या कार्ड की जानकारी लगती है, इसलिए मैंने इसे नहीं पढ़ा और इसे सहेजा नहीं गया। अपनी "
              "सुरक्षा के लिए कार्ड, आधार, PAN, चेक, स्टेटमेंट या OTP की फोटो कभी साझा न करें। कृपया अपना सवाल लिखें।",
        "hinglish": "Is image mein personal ya card details lag rahi hain, isliye maine ise nahi padha aur ise save nahi "
                    "kiya gaya. Apni safety ke liye card, Aadhaar, PAN, cheque, statement ya OTP ki photo kabhi share na "
                    "karein. Kripya apna sawal type karein."},
    "image_unreadable": {
        "en": "I couldn't find a banking question or message in this image. Please upload a clear screenshot of the "
              "error or notice, or type your question.",
        "hi": "इस तस्वीर में मुझे कोई बैंकिंग सवाल या संदेश नहीं मिला। कृपया त्रुटि या सूचना का साफ स्क्रीनशॉट भेजें, या अपना सवाल लिखें।",
        "hinglish": "Is image mein mujhe koi banking sawal ya message nahi mila. Kripya error ya notice ka clear "
                    "screenshot bhejein, ya apna sawal type karein."},
    "image_invalid": {
        "en": "I can only read PNG or JPEG images up to {mb} MB. Please try another screenshot.",
        "hi": "मैं केवल {mb} MB तक की PNG या JPEG तस्वीरें पढ़ सकता हूं। कृपया दूसरा स्क्रीनशॉट आज़माएं।",
        "hinglish": "Main sirf {mb} MB tak ki PNG ya JPEG images padh sakta hoon. Kripya doosra screenshot try karein."},
    "image_unavailable": {
        "en": "Reading images is not available right now. Please type your question.",
        "hi": "अभी तस्वीरें पढ़ना उपलब्ध नहीं है। कृपया अपना सवाल लिखें।",
        "hinglish": "Abhi images padhna available nahi hai. Kripya apna sawal type karein."},
    "image_read": {
        "en": "From your image: \"{text}\"",
        "hi": "आपकी तस्वीर से: \"{text}\"",
        "hinglish": "Aapki image se: \"{text}\""},
    "image_error_help": {
        "en": "I can't confirm the cause from this screenshot. Check the relevant status in the AU 0101 app before retrying any payment or transfer. If the issue continues, open Help and Support in AU 0101 or contact AU customer care. Never share your OTP, PIN or password.",
        "hi": "मैं इस स्क्रीनशॉट से कारण की पुष्टि नहीं कर सकता। किसी भुगतान या ट्रांसफर को दोबारा करने से पहले AU 0101 ऐप में उसका स्टेटस जाँचें। समस्या बनी रहे तो AU 0101 में Help and Support खोलें या AU ग्राहक सेवा से संपर्क करें। OTP, PIN या पासवर्ड साझा न करें।",
        "hinglish": "Main is screenshot se wajah confirm nahi kar sakta. Koi payment ya transfer dobara karne se pehle AU 0101 app mein uska status check karein. Problem rahe to AU 0101 mein Help and Support kholen ya AU customer care se baat karein. Apna OTP, PIN ya password share na karein."},
}


def t(key: str, lang: str, **kw) -> str:
    entry = T[key]
    text = entry.get(lang) or entry["en"]
    return text.format(**kw) if kw else text


# Follow-up suggestion chips by language
CHIPS = {
    "documents": {"en": "Documents required", "hi": "ज़रूरी दस्तावेज़", "hinglish": "Documents kya chahiye"},
    "min_balance": {"en": "Minimum balance", "hi": "न्यूनतम बैलेंस", "hinglish": "Minimum balance"},
    "interest": {"en": "Interest rate", "hi": "ब्याज दर", "hinglish": "Interest rate"},
    "eligibility": {"en": "Eligibility", "hi": "पात्रता", "hinglish": "Eligibility"},
    "fees": {"en": "Fees and charges", "hi": "शुल्क", "hinglish": "Fees aur charges"},
    "compare": {"en": "Compare accounts", "hi": "खातों की तुलना", "hinglish": "Accounts compare karein"},
    "emi_calc": {"en": "EMI calculator", "hi": "EMI कैलकुलेटर", "hinglish": "EMI calculator"},
    "fd_calc": {"en": "FD calculator", "hi": "FD कैलकुलेटर", "hinglish": "FD calculator"},
    "schedule": {"en": "Latest schedule of charges", "hi": "नवीनतम शुल्क अनुसूची", "hinglish": "Latest schedule of charges"},
    "apply": {"en": "How to apply", "hi": "आवेदन कैसे करें", "hinglish": "Apply kaise karein"},
    "features": {"en": "Features and benefits", "hi": "सुविधाएं और लाभ", "hinglish": "Features aur benefits"},
}
