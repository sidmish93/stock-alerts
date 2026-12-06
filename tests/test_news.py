"""Headline follow-up: matching, and not sending the same story twice."""

import datetime
import unittest
from pathlib import Path

from alerts.news import (
    Headline,
    format_story,
    is_wrap,
    match_phrases,
    mentions,
    plan,
    previous_close,
    residue,
    same_story,
    stories_for,
    _rss_entries,
    _sitemap_entries,
)
from alerts.state import AlertLog
from alerts.universe import Watched
from alerts import market_hours

IST = market_hours.IST


def at(day, hour, minute=0):
    return datetime.datetime(2026, 11, day, hour, minute, tzinfo=IST)


def headline(title, source, url, day=20, hour=10, minute=40):
    return Headline(title, source, url, at(day, hour, minute))


TATA = Watched("TATAELXSI", "Tata Elxsi")
NSE = Watched("NSE", "National Stock Exchange", exchange="BO")


class Matching(unittest.TestCase):
    def test_the_company_name_matches_and_a_short_ticker_does_not(self):
        phrases = match_phrases("NSE", "National Stock Exchange")
        self.assertIn("national stock exchange", phrases)
        self.assertNotIn("nse", phrases)
        self.assertTrue(mentions("National Stock Exchange sets a volume record", phrases))
        self.assertFalse(mentions("NSE to tighten trading rules", phrases))

    def test_a_distinctive_ticker_matches(self):
        phrases = match_phrases("TATAELXSI", "Tata Elxsi")
        self.assertTrue(mentions("TATAELXSI wins a large deal", phrases))
        self.assertTrue(mentions("Tata Elxsi wins a large deal", phrases))

    def test_a_short_leftover_is_not_the_company(self):
        urban = match_phrases("URBANCO", "Urban Company")
        self.assertIn("urban company", urban)
        self.assertNotIn("urban", urban)
        self.assertFalse(mentions("A debate on urban planning in Mumbai", urban))
        self.assertTrue(mentions("Urban Company files a draft prospectus", urban))

        leap = match_phrases("LEAPIND", "LEAP India")
        self.assertFalse(mentions("A quantum leap in quarterly profit", leap))
        self.assertTrue(mentions("LEAP India plans another warehouse", leap))

    def test_a_one_word_name_still_matches(self):
        phrases = match_phrases("THERMAX", "Thermax")
        self.assertTrue(mentions("Thermax wins a large boiler order", phrases))
        reliance = match_phrases("RELIANCE", "Reliance Industries")
        self.assertTrue(mentions("Reliance profit beats estimates", reliance))
        self.assertTrue(mentions("Reliance Industries poised for an earnings breakout", reliance))
        self.assertFalse(mentions("India's defence self-reliance begins in the mines", reliance))
        self.assertFalse(mentions("Firms are spreading cloud reliance across providers", reliance))
        self.assertFalse(mentions("Solar industry seeks to cut reliance on imported machinery", reliance))

    def test_an_ordinary_word_is_not_the_company(self):
        supreme = match_phrases("SUPREMEIND", "Supreme Industries")
        self.assertTrue(mentions("Supreme Industries profit rises", supreme))
        self.assertFalse(mentions("Supreme Court rejects the plea", supreme))

        cummins = match_phrases("CUMMINSIND", "Cummins India")
        self.assertTrue(mentions("Cummins India wins an export order", cummins))
        self.assertFalse(mentions("Pat Cummins says the series will be hard", cummins))

        concor = match_phrases("CONCOR", "Container Corporation Of India")
        self.assertTrue(mentions("Container Corporation wins a port order", concor))
        self.assertFalse(mentions("Couple kill a man by suffocating him inside a container", concor))

        systems = match_phrases("RSYSTEMS", "R Systems")
        self.assertTrue(mentions("R Systems appoints a chief AI officer", systems))
        self.assertFalse(mentions("Firms are asked to upgrade encryption systems", systems))

        fintech = match_phrases("POLICYBZR", "PB Fintech")
        self.assertTrue(mentions("PB Fintech profit beats estimates", fintech))
        self.assertTrue(mentions("Policybazaar profit beats estimates", fintech))
        self.assertFalse(mentions("Razorpay, a fintech firm, files an updated DRHP", fintech))

        lic = match_phrases("LICI", "Life Insurance Corporation of India")
        self.assertTrue(mentions("Life Insurance Corporation declares a dividend", lic))
        self.assertTrue(mentions("LIC declares a dividend", lic))
        self.assertFalse(mentions("Bajaj Life Insurance launches an index fund", lic))

        gic = match_phrases("GICRE", "General Insurance Corporation")
        self.assertTrue(mentions("General Insurance Corporation faces a penalty", gic))
        self.assertFalse(mentions("IndusInd General Insurance launches wedding cover", gic))

        medanta = match_phrases("MEDANTA", "Global Health")
        self.assertTrue(mentions("Medanta opens a new hospital", medanta))
        self.assertFalse(mentions("India accounted for the highest share of the global health burden", medanta))

        clean = match_phrases("CLEAN", "Clean Science and Technology")
        self.assertTrue(mentions("Clean Science profit rises", clean))
        self.assertFalse(mentions("The state wants a shift to clean energy", clean))

        persistent = match_phrases("PERSISTENT", "Persistent Systems")
        self.assertTrue(mentions("Persistent Systems wins a multi-year deal", persistent))
        self.assertFalse(mentions("Economists see persistent inflation risks", persistent))

        brigade = match_phrases("BRIGADE", "Brigade Enterprises")
        self.assertTrue(mentions("Brigade Enterprises buys a land parcel", brigade))
        self.assertFalse(mentions("A deleted photo appears to show an IRGC brigade", brigade))

        lg = match_phrases("LGEINDIA", "LG Electronics India")
        self.assertTrue(mentions("LG Electronics India promoter to sell a stake", lg))
        self.assertFalse(mentions("Samsung Electronics shares fall after the US curbs", lg))
        self.assertFalse(mentions("Electronics export from India crosses a record", lg))

        au = match_phrases("AUBANK", "AU Small Finance Bank")
        self.assertTrue(mentions("AU Small Finance Bank submits a list of MD candidates", au))
        self.assertFalse(mentions("Equitas Small Finance Bank looks for a new MD", au))

        zf = match_phrases("ZFCVINDIA", "ZF Commercial Vehicle Control Systems India")
        self.assertTrue(mentions("ZF Commercial Vehicle wins a truck order", zf))
        self.assertFalse(mentions("New PUC norms for commercial vehicle owners", zf))

        grid = match_phrases("POWERGRID", "Power Grid Corporation of India")
        self.assertTrue(mentions("Power Grid bets on drones to build transmission lines", grid))
        self.assertFalse(mentions("The plant was synchronised with the national power grid", grid))
        self.assertFalse(mentions("Power grid integration with ASEAN is promising", grid))

        mcx = match_phrases("MCX", "Multi Commodity Exchange of India")
        self.assertTrue(mentions("Jefferies reaffirms buy on MCX and raises its target", mcx))
        self.assertTrue(mentions("MCX trading momentum strengthens as UBS stays bullish", mcx))
        self.assertTrue(mentions("A fund increases its stake in MCX", mcx))
        self.assertFalse(mentions("Gold price jumps but stays below the rate on MCX", mcx))
        self.assertFalse(mentions("MCX gold sinks as the dollar rises", mcx))
        self.assertFalse(mentions("Gold is down Rs 1,300 a kg on MCX", mcx))

        ioc = match_phrases("IOC", "Indian Oil Corporation")
        self.assertTrue(mentions("IOC profit rises on refining margins", ioc))
        self.assertFalse(mentions("India's Olympics bid goes before the IOC today", ioc))

        siemens = match_phrases("SIEMENS", "Siemens")
        self.assertTrue(mentions("Siemens launches an engineering tool for smaller firms", siemens))
        self.assertFalse(mentions("Siemens Energy shares rally after the dividend", siemens))

        self.assertFalse(mentions("Only BS-VI vehicles, the Supreme courts remark", match_phrases("SUPREMEIND", "Supreme Industries")))
        self.assertFalse(mentions("A thank you for the Marty Supreme movie team", match_phrases("SUPREMEIND", "Supreme Industries")))
        self.assertFalse(mentions("Australia captain Cummins is under pressure as the sandpapergate scandal deepens", match_phrases("CUMMINSIND", "Cummins India")))

        self.assertFalse(mentions("An Italian craftsman father and a career in physics", match_phrases("CRAFTSMAN", "Craftsman Automation")))
        self.assertTrue(mentions("Craftsman Automation bags a machining order", match_phrases("CRAFTSMAN", "Craftsman Automation")))
        self.assertFalse(mentions("Owaisi names Chandrashekhar Azad as the CM face", match_phrases("AZAD", "Azad Engineering")))
        self.assertTrue(mentions("Azad Engineering bags a defence order", match_phrases("AZAD", "Azad Engineering")))
        self.assertFalse(mentions("Punjab Kings appoint Paras Mhambrey as bowling coach", match_phrases("PARAS", "Paras Defence")))
        self.assertFalse(mentions("Rice stays undercooked in a new Prestige cooker, so the company is told to pay", match_phrases("PRESTIGE", "Prestige Estates Projects")))
        self.assertTrue(mentions("Prestige group buys a hotel stake", match_phrases("PRESTIGE", "Prestige Estates Projects")))
        self.assertFalse(mentions("Trent Boult is released by Mumbai Indians", match_phrases("TRENT", "Trent")))
        self.assertTrue(mentions("Trent loses its Sensex seat in the reshuffle", match_phrases("TRENT", "Trent")))
        self.assertFalse(mentions("A threat against Arvind Kejriwal and his daughter", match_phrases("ARVIND", "Arvind")))
        self.assertFalse(mentions("IBM CEO Arvind Krishna says the split is unlikely", match_phrases("ARVIND", "Arvind")))
        self.assertFalse(mentions("Fall of a titan: Nvidia CEO Jensen Huang steps back", match_phrases("TITAN", "Titan Company")))
        self.assertTrue(mentions("Titan expands its premium watch stores", match_phrases("TITAN", "Titan Company")))

        nuvama = match_phrases("NUVAMA", "Nuvama Wealth Management")
        self.assertTrue(mentions("Nuvama Wealth Management profit rises", nuvama))
        self.assertFalse(mentions("Jefferies and Nuvama stay bullish on NTPC after results", nuvama))

        lic = match_phrases("LICI", "Life Insurance Corporation of India")
        self.assertTrue(mentions("LIC profit jumps on a better margin", lic))
        self.assertFalse(mentions("LIC Housing Finance profit grows 12%", lic))

        auto = match_phrases("M&M", "Mahindra & Mahindra")
        finance = match_phrases("M&MFIN", "Mahindra & Mahindra Financial Services")
        self.assertTrue(mentions("Mahindra & Mahindra reports record SUV sales", auto))
        self.assertFalse(mentions("Mahindra & Mahindra reports record SUV sales", finance))
        self.assertTrue(mentions("Mahindra & Mahindra Financial Services profit rises", finance))

        birla = match_phrases("ABCAPITAL", "Aditya Birla Capital")
        self.assertTrue(mentions("Aditya Birla Capital profit rises 38%", birla))
        self.assertFalse(mentions("Aditya Birla Renewables signs an agreement", birla))
        self.assertFalse(mentions("Aditya Birla Lifestyle bets on festive demand", birla))

        self.assertFalse(mentions("The Iranian supreme leader warns of war", match_phrases("SUPREMEIND", "Supreme Industries")))
        self.assertFalse(mentions("Lenders accept Supreme Housing's settlement offer", match_phrases("SUPREMEIND", "Supreme Industries")))
        self.assertFalse(mentions("NASA invites names for a trip to Saturn's moon Titan", match_phrases("TITAN", "Titan Company")))
        self.assertFalse(mentions("A funding round led by Titan Capital", match_phrases("TITAN", "Titan Company")))
        self.assertFalse(mentions("She watched footage of Operation Blue Star", match_phrases("BLUESTARCO", "Blue Star")))
        self.assertTrue(mentions("Blue Star revenue rises 21%", match_phrases("BLUESTARCO", "Blue Star")))
        self.assertFalse(mentions("HSBC looks to lessen China reliance", match_phrases("RELIANCE", "Reliance Industries")))
        self.assertFalse(mentions("NCLT rejects the Reliance Infra resolution plan", match_phrases("RELIANCE", "Reliance Industries")))
        self.assertFalse(mentions("ED attaches assets of the Reliance Anil Ambani group", match_phrases("RELIANCE", "Reliance Industries")))
        self.assertTrue(mentions("Reliance Industries plans a coal gasification project", match_phrases("RELIANCE", "Reliance Industries")))
        self.assertFalse(mentions("China blocks the acquisition of ABB robotics", match_phrases("ABB", "ABB India")))
        self.assertTrue(mentions("ABB India wins an electrification order", match_phrases("ABB", "ABB India")))

        self.assertFalse(mentions("Jindal Supreme India IPO GMP ahead of the launch", match_phrases("SUPREMEIND", "Supreme Industries")))
        self.assertTrue(mentions("Supreme Industries profit rises", match_phrases("SUPREMEIND", "Supreme Industries")))
        self.assertFalse(mentions("Asian Games: IOC chief gives a thumbs up to the accommodation", match_phrases("IOC", "Indian Oil Corporation")))
        self.assertFalse(mentions("Siemens Gamesa produced recyclable wind turbine blades", match_phrases("SIEMENS", "Siemens")))
        self.assertTrue(mentions("Siemens launches an engineering tool for smaller firms", match_phrases("SIEMENS", "Siemens")))
        self.assertFalse(mentions("America's power grid is heading toward an electricity crunch", match_phrases("POWERGRID", "Power Grid Corporation of India")))
        self.assertFalse(mentions("The state power grid announces cuts of up to 15 hours", match_phrases("POWERGRID", "Power Grid Corporation of India")))
        self.assertFalse(mentions("US declares a power grid emergency across 13 states", match_phrases("POWERGRID", "Power Grid Corporation of India")))
        self.assertFalse(mentions("Zelenskyy says Russia hit the power grid again", match_phrases("POWERGRID", "Power Grid Corporation of India")))
        self.assertTrue(mentions("Power Grid board approves a fundraise", match_phrases("POWERGRID", "Power Grid Corporation of India")))
        self.assertFalse(mentions("How India's princely states promoted fusion cooking", match_phrases("FUSION", "Fusion Finance")))
        self.assertFalse(mentions("Fusion CX sets a price band for its IPO", match_phrases("FUSION", "Fusion Finance")))
        self.assertTrue(mentions("Fusion Finance profit rises", match_phrases("FUSION", "Fusion Finance")))
        self.assertFalse(mentions("Manipur selects graduates for semiconductor SMT training", match_phrases("SMT", "Sahajanand Medical Technologies")))
        self.assertTrue(mentions("Sahajanand Medical Technologies sets its IPO price band", match_phrases("SMT", "Sahajanand Medical Technologies")))
        self.assertFalse(mentions("Tennessee court saves Christa Gail Pike an hour before execution", match_phrases("GAIL", "GAIL India")))
        self.assertTrue(mentions("GAIL looks to sell its stake in the US shale business", match_phrases("GAIL", "GAIL India")))
        self.assertFalse(mentions("Poor is temporary, broke is eternal life lessons from a businessman", match_phrases("ETERNAL", "Eternal")))
        self.assertTrue(mentions("Eternal profit soars on quick commerce", match_phrases("ETERNAL", "Eternal")))
        self.assertFalse(mentions("ICICI Prudential MF and Kotak MF are top buyers in the anchor round", match_phrases("ICICIPRULI", "ICICI Prudential Life Insurance Co")))
        self.assertFalse(mentions("ICICI Prudential AMC profit rises 6%", match_phrases("ICICIPRULI", "ICICI Prudential Life Insurance Co")))
        self.assertFalse(mentions("Raymond raises funds from ICICI Prudential real estate development fund", match_phrases("ICICIPRULI", "ICICI Prudential Life Insurance Co")))
        self.assertTrue(mentions("ICICI Prudential Life profit rises 25%", match_phrases("ICICIPRULI", "ICICI Prudential Life Insurance Co")))
        self.assertFalse(mentions("Arvind SmartSpaces bookings cross Rs 500 crore", match_phrases("ARVIND", "Arvind")))
        self.assertFalse(mentions("Axis Bank appoints Arvind Subramanian as a director", match_phrases("ARVIND", "Arvind")))
        self.assertFalse(mentions("Niti Aayog's Arvind Virmani keeps the GDP forecast at 7%", match_phrases("ARVIND", "Arvind")))
        self.assertTrue(mentions("Arvind Q2 revenue hits a record", match_phrases("ARVIND", "Arvind")))
        self.assertFalse(mentions("Gold edges higher: will MCX rates break the resistance", match_phrases("MCX", "Multi Commodity Exchange of India")))
        self.assertFalse(mentions("Gold price slips ahead of US jobs data, MCX closed for Gandhi Jayanti", match_phrases("MCX", "Multi Commodity Exchange of India")))
        self.assertFalse(mentions("MCX spot gold is down from its January peak", match_phrases("MCX", "Multi Commodity Exchange of India")))
        self.assertTrue(mentions("MCX shares fell with gold but Jefferies sees 32% upside", match_phrases("MCX", "Multi Commodity Exchange of India")))
        self.assertFalse(mentions("Gold rates rise: check today's MCX prices", match_phrases("MCX", "Multi Commodity Exchange of India")))
        self.assertFalse(mentions("Gold trading strategy: MCX traders eye key price levels", match_phrases("MCX", "Multi Commodity Exchange of India")))
        self.assertTrue(mentions("MCX shares jump as gold and silver futures rise", match_phrases("MCX", "Multi Commodity Exchange of India")))

        amber = match_phrases("AMBER", "Amber Enterprieses")
        self.assertTrue(mentions("Amber Enterprises profit falls on a one-time loss", amber))
        self.assertFalse(mentions("Olympic champion Amber Glenn wins gold", amber))
        self.assertFalse(mentions("Harry split with his wife Amber Mozo", amber))

        sail = match_phrases("SAIL", "Steel Authority of India")
        self.assertTrue(mentions("SAIL output grows 8% in August", sail))
        self.assertFalse(mentions("Patience can help you sail through life's storms", sail))
        self.assertFalse(mentions("The ship sets sail on its first arctic voyage", sail))

        self.assertFalse(mentions("Generals are removed from the supreme military command", match_phrases("SUPREMEIND", "Supreme Industries")))
        self.assertFalse(mentions("He receives the supreme state award", match_phrases("SUPREMEIND", "Supreme Industries")))
        self.assertFalse(mentions("Supreme Universal secures a redevelopment plot", match_phrases("SUPREMEIND", "Supreme Industries")))
        self.assertFalse(mentions("The firm unveils FWD Supreme Lite", match_phrases("SUPREMEIND", "Supreme Industries")))
        self.assertFalse(mentions("Arvind Panagariya pitches new employment regions", match_phrases("ARVIND", "Arvind")))
        self.assertFalse(mentions("ICICI Prudential Mutual Fund launches 3 life cycle funds", match_phrases("ICICIPRULI", "ICICI Prudential Life Insurance Co")))
        self.assertFalse(mentions("ICICI Prudential value fund turns a SIP into Rs 2 crore", match_phrases("ICICIPRULI", "ICICI Prudential Life Insurance Co")))
        self.assertFalse(mentions("RBI approves ICICI Prudential AMC's stake buy in AU Bank", match_phrases("ICICIPRULI", "ICICI Prudential Life Insurance Co")))
        self.assertFalse(mentions("Scientists discuss reaching Titan on a roadmap beyond Mars", match_phrases("TITAN", "Titan Company")))
        self.assertFalse(mentions("The IPO can take a page from a Hong Kong titan", match_phrases("TITAN", "Titan Company")))
        self.assertFalse(mentions("Ambani's tech titan IPO story is not yet credible", match_phrases("TITAN", "Titan Company")))
        self.assertTrue(mentions("Titan profit soars on jewellery sales", match_phrases("TITAN", "Titan Company")))
        self.assertFalse(mentions("Typing in an eternal limbo", match_phrases("ETERNAL", "Eternal")))
        self.assertFalse(mentions("Eternal disgrace: a militia places a bounty on Trump", match_phrases("ETERNAL", "Eternal")))
        self.assertTrue(mentions("Five-Star Business Finance profit rises", match_phrases("FIVESTAR", "Five-Star Business Finance")))
        self.assertFalse(mentions("She did a five star job of washing dishes", match_phrases("FIVESTAR", "Five-Star Business Finance")))
        self.assertFalse(mentions("A five star restroom in China goes viral", match_phrases("FIVESTAR", "Five-Star Business Finance")))
        self.assertFalse(mentions("FIFA: five star Senegal keep their World Cup hopes alive", match_phrases("FIVESTAR", "Five-Star Business Finance")))
        self.assertTrue(mentions("SP Apparels profit rises", match_phrases("SPAL", "SP Apparels")))
        self.assertFalse(mentions("NCLT refuses to reinstate the Juliet Apparels founder", match_phrases("SPAL", "SP Apparels")))
        self.assertTrue(mentions("Cyient profit jumps 90%", match_phrases("CYIENT", "Cyient")))
        self.assertFalse(mentions("Cyient DLM profit doubles and Kotak downgrades it", match_phrases("CYIENT", "Cyient")))
        self.assertFalse(mentions("Iran's supreme leaders funeral unfolds", match_phrases("SUPREMEIND", "Supreme Industries")))
        self.assertFalse(mentions("Flying Wedge unveils FWD Supreme, with a first flight in Q3", match_phrases("SUPREMEIND", "Supreme Industries")))
        self.assertFalse(mentions("Marty Supreme ott release: where to watch the film", match_phrases("SUPREMEIND", "Supreme Industries")))
        self.assertTrue(mentions("Supreme Industries profit rises", match_phrases("SUPREMEIND", "Supreme Industries")))
        self.assertFalse(mentions("Sikkim dear prestige lottery result is out", match_phrases("PRESTIGE", "Prestige Estates Projects")))
        self.assertTrue(mentions("Prestige Estates buys a land parcel", match_phrases("PRESTIGE", "Prestige Estates Projects")))
        self.assertFalse(mentions("Time named the Chinese titan Tencent's boss, who is Ma Huateng", match_phrases("TITAN", "Titan Company")))
        self.assertFalse(mentions("ITC Hotels profit jumps 51%", match_phrases("ITC", "ITC")))
        self.assertTrue(mentions("ITC profit rises on cigarette prices", match_phrases("ITC", "ITC")))
        self.assertFalse(mentions("Sir Sobha Singh's sons appeal in the Ambassador Hotel matter", match_phrases("SOBHA", "Sobha")))
        self.assertTrue(mentions("Sobha sales bookings rise", match_phrases("SOBHA", "Sobha")))
        self.assertFalse(mentions("A heatwave pushed New England's power grid to its limit", match_phrases("POWERGRID", "Power Grid Corporation of India")))
        self.assertFalse(mentions("Metal stocks now depend on the worlds power grid", match_phrases("POWERGRID", "Power Grid Corporation of India")))
        self.assertFalse(mentions("Gold rate today: is it the right time to invest, as MCX prices dip", match_phrases("MCX", "Multi Commodity Exchange of India")))
        self.assertFalse(mentions("Gold and silver rates today: will the MCX price rally continue, experts set a target", match_phrases("MCX", "Multi Commodity Exchange of India")))
        self.assertTrue(mentions("Jefferies raises its target on MCX after the volume jump", match_phrases("MCX", "Multi Commodity Exchange of India")))
        self.assertFalse(mentions("Bonus issue alert: multibagger Titan Biotech announces a 1:4 bonus", match_phrases("TITAN", "Titan Company")))
        self.assertTrue(mentions("Titan profit soars on jewellery sales", match_phrases("TITAN", "Titan Company")))
        self.assertFalse(mentions("Emami Paper hits the upper circuit as profit surges", match_phrases("EMAMILTD", "Emami")))
        self.assertTrue(mentions("Emami profit rises on a volume recovery", match_phrases("EMAMILTD", "Emami")))

        escorts = match_phrases("ESCORTS", "Escorts Kubota")
        self.assertTrue(mentions("Escorts Kubota tractor sales rise 19%", escorts))
        self.assertFalse(mentions("Police escorts for the NEET re-exam", escorts))
        self.assertFalse(mentions("Fortis Escorts launches a cardiac care initiative", escorts))

    def test_a_roundup_is_not_a_reason(self):
        self.assertTrue(is_wrap("10 stocks rally up to 6%, Tata Elxsi leads"))
        self.assertTrue(is_wrap("Stock picks today: Physicswallah, Thermax, Adani Ports"))
        self.assertTrue(is_wrap("Buy, sell or hold: Canara Bank, MTAR Technologies, Infosys"))
        self.assertTrue(is_wrap("November auto sales live updates: Maruti, Tata Motors, Bajaj Auto"))
        self.assertTrue(is_wrap("Cement stocks today: UltraTech, Shree Cement, Dalmia Bharat"))
        self.assertTrue(is_wrap("Chartist Talk: Sudeep Shah picks Groww, Coforge for next week"))
        self.assertTrue(is_wrap("Stock radar: Ashok Leyland is showing signs of recovery"))
        self.assertTrue(is_wrap("Motilal Oswal's 25 top stock picks after the earnings season"))
        self.assertTrue(is_wrap("ONGC to Indraprastha Gas: Motilal Oswal's top oil and gas bets"))
        self.assertTrue(is_wrap("Saturday bank holiday: SBI, HDFC Bank, ICICI Bank"))
        self.assertTrue(is_wrap("Why United Spirits and Radico will be in focus on Thursday"))
        self.assertTrue(is_wrap("Jewellery stocks decline and Titan leads the losses"))
        self.assertTrue(is_wrap("Why the stock market is rising today"))
        self.assertTrue(is_wrap("Oil India among 31 companies turning ex-record date this week"))
        self.assertTrue(is_wrap("ABB India, Kaynes Technology, Cummins and more: Q2 review"))
        self.assertTrue(is_wrap("HAL is range-bound: what Goldman Sachs, Nuvama and other brokerages expect"))
        self.assertTrue(is_wrap("Nvidia trades cheaper than Tech Mahindra and LTIMindtree"))
        self.assertTrue(is_wrap("Trump tariffs: Navin Fluorine, Welspun, Thermax and KEI among key stocks"))
        self.assertTrue(is_wrap("ITC and HDFC Bank among top laggards as the Nifty falls"))
        self.assertTrue(is_wrap("Eternal to Titan among Motilal Oswal's muhurat picks"))
        self.assertTrue(is_wrap("Motilal Oswal's 10 Samvat stock bets"))
        self.assertTrue(is_wrap("HDFC Bank, ICICI Bank and these companies may benefit"))
        self.assertTrue(is_wrap("What the 8th pay commission means for spending"))
        self.assertTrue(is_wrap("Asian Paints, Coal India and 6 more stocks go ex-dividend"))
        self.assertTrue(is_wrap("The fund raises stakes in Indus Towers and 11 others"))
        self.assertTrue(is_wrap("Trick or treat: ITC and Swiggy delivered a halloween return"))
        self.assertTrue(is_wrap("Ather Energy to Laurus Labs: top five multibagger stocks"))
        self.assertFalse(is_wrap("Laurus Labs shares tumble 9% after promoters sell a stake worth Rs 500 crore, multibagger stock up 122% in one year"))
        self.assertFalse(is_wrap("Dividend alert: multibagger Arvind sets a record date for the payout"))
        self.assertFalse(is_wrap("PB Fintech shares slide up to 8% after Temasek likely sells a 2% stake"))
        self.assertFalse(is_wrap("Premier Energies shares rise up to 2% as it agrees to acquire a 10% stake"))
        self.assertFalse(is_wrap("Jubilant Foodworks shares may rally up to 47%, says Motilal Oswal"))
        self.assertFalse(is_wrap("Titan Q2 results preview: profit may rise up to 27%"))
        self.assertTrue(is_wrap("Hospital stocks fall up to 6% as Apollo, Fortis and KIMS tumble"))
        self.assertTrue(is_wrap("TCS among IDBI Capital's preferred large cap picks"))
        self.assertFalse(is_wrap("Lodha is preferred over DLF and Godrej Properties"))
        self.assertTrue(is_wrap("From CEAT Jio Financial and 360 One to Cyient Motilal sees up to 37%"))
        self.assertFalse(is_wrap("From a loss to a profit, Motilal sees up to 20% upside in CEAT"))
        self.assertTrue(is_wrap("Can auto stocks beat the GST hangover"))
        self.assertTrue(is_wrap("Ambit sees a buying opportunity in power stocks"))
        self.assertTrue(is_wrap("Compare revised rates of Kotak Mahindra Bank and Axis Bank"))
        self.assertTrue(is_wrap("Dividend stocks: Bharat Rasayan, Sansera, last day to buy shares to qualify"))
        self.assertTrue(is_wrap("Angel One and Tips Music dividend record date"))
        self.assertTrue(is_wrap("Two stocks to sell today: United Spirits and MCX"))
        self.assertTrue(is_wrap("Quote of the day: poor is eternal, says Robert Kiyosaki"))
        self.assertTrue(is_wrap("How have India's retail stock darlings fared from their peaks"))
        self.assertTrue(is_wrap("MFs pick Coal India and LIC among large caps"))
        self.assertTrue(is_wrap("Kotak Mahindra to Eternal: five stocks defying gravity"))
        self.assertTrue(is_wrap("Adani stocks soar up to 12% and Jefferies sees upside in others"))
        self.assertTrue(is_wrap("Proverb of the day: if you don't like the weather, wait"))
        self.assertTrue(is_wrap("HSBC picks ICICI Bank, Titan and 8 other stocks"))
        self.assertTrue(is_wrap("Market trading guide: Paytm among 2 stock recommendations for Wednesday"))
        self.assertTrue(is_wrap("Mcap of five of the top 10 most valued firms erodes, and TCS takes the biggest hit"))
        self.assertFalse(is_wrap("Sumeet Bagadia picks Prestige Estates for 17% upside"))
        self.assertTrue(is_wrap("TCS, MSCI and Iran: the week that was"))
        self.assertTrue(is_wrap("Rupak De picks Laurus Labs and Eternal for the week"))
        self.assertTrue(is_wrap("Q1 results today: Reliance, JSW Steel among 33 companies announcing earnings"))
        self.assertTrue(is_wrap("Q1 results today: HDB Financial among 40 firms to announce earnings"))
        self.assertTrue(is_wrap("Q1 results today: Bajaj Auto among companies to share earnings"))
        self.assertTrue(is_wrap("Divis Labs, Muthoot and CDSL among over 30 firms to share earnings"))
        self.assertTrue(is_wrap("Tata Motors and ITC Hotels among firms to announce earnings this week"))
        self.assertTrue(is_wrap("Lenskart and Apollo among 150 other firms to declare earnings"))
        self.assertTrue(is_wrap("JSW Steel and HAL among others to declare results"))
        self.assertTrue(is_wrap("Lenskart and Groww among five companies added to an index"))
        self.assertTrue(is_wrap("TCS and GM Breweries among ten firms to announce earnings"))
        self.assertTrue(is_wrap("ITC Hotels and Manappuram among stocks bought and sold by mutual funds"))
        self.assertTrue(is_wrap("Dixon Q4 results date, dividend news and share price history"))
        self.assertTrue(is_wrap("Sikkim dear supreme weekly lottery result is out"))
        self.assertTrue(is_wrap("Gokaldas and KPR Mill and other textile stocks soared"))
        self.assertTrue(is_wrap("HDFC Bank and NTPC among top winners losers in the Nifty 500 review"))
        self.assertTrue(is_wrap("Highest FD interest rates of 5 major banks, SBI and HDFC Bank"))
        self.assertTrue(is_wrap("Compare rates from SBI, HDFC Bank and other lenders"))
        self.assertFalse(is_wrap("Reliance and others seek mediation in the basin dispute"))
        self.assertFalse(is_wrap("ITC Q4 profit rises 5% and beats estimates"))
        self.assertFalse(is_wrap("HDFC Bank reduces MCLR on short-term tenures"))
        self.assertTrue(is_wrap("Dixon and Paras Defence among 14 new stocks added by a mutual fund"))
        self.assertTrue(is_wrap("Angel One and CAMS among JP Morgan's preferred bets on SIPs"))
        self.assertTrue(is_wrap("BharatPe and Paytm among 8 Indian fintechs in a global top list"))
        self.assertTrue(is_wrap("July car offers: Tata, Hyundai, Maruti and other brands roll out discounts"))
        self.assertTrue(is_wrap("Financial changes from July 1: 6 key updates on cards and deadlines"))
        self.assertTrue(is_wrap("Sensex falls 50 points and Eternal and Tech Mahindra rise 1%"))
        self.assertTrue(is_wrap("IPO GMP today: Indo MIM tops Lohia Corp in the grey market"))
        self.assertFalse(is_wrap("Indo MIM IPO GMP signals a 38% listing premium"))
        self.assertFalse(is_wrap("Cyient Q1 results: profit jumps 90%"))
        self.assertTrue(is_wrap("The biggest winners from India's coffee craze may not sell coffee"))
        self.assertTrue(is_wrap("Tata Aeris vs Maruti Dzire: mileage, price, engine and transmission comparison"))
        self.assertTrue(is_wrap("Independence Day 2026: India PSU history, nationalisation and LIC"))
        self.assertFalse(mentions("iPhone 17 price drops at Reliance Digital, check offers", match_phrases("RELIANCE", "Reliance Industries")))
        self.assertFalse(mentions("Flipkart vs Reliance Digital: check where to buy the iPhone cheaper", match_phrases("RELIANCE", "Reliance Industries")))
        self.assertTrue(mentions("Reliance Digital opens 100 stores", match_phrases("RELIANCE", "Reliance Industries")))
        self.assertTrue(is_wrap("TCS, Wipro and other IT stocks rebound up to 6%"))
        self.assertTrue(is_wrap("Stock market today: Sensex gains and TCS and Infosys lead"))
        self.assertTrue(is_wrap("Amazon vs Flipkart vs Reliance Digital: who is offering the biggest discount"))
        self.assertTrue(is_wrap("NSE vs BSE vs MCX: who created the most wealth"))
        self.assertFalse(is_wrap("HDFC Bank vs ICICI Bank: which stock offers the better reward"))
        self.assertFalse(is_wrap("TCS share price today: Citi cuts its target and keeps a sell"))
        self.assertFalse(is_wrap("Asian Paints sets a record date for its interim dividend"))
        self.assertFalse(is_wrap("Infosys declares an interim dividend, check the record date"))
        self.assertFalse(is_wrap("CreditAccess Grameen to raise $175 million from DBS, Standard Chartered and others"))
        self.assertFalse(is_wrap("HDFC Bank increases FD interest rates by up to 50 bps"))
        self.assertFalse(is_wrap("The order is worth Rs 500 crore and more than the last one"))
        self.assertFalse(is_wrap("Cummins India Q2 results review: the broker sees upside"))
        self.assertFalse(is_wrap("The stock picks up after the order"))
        self.assertFalse(is_wrap("Tata Elxsi wins a Rs 500 crore deal"))
        self.assertFalse(is_wrap("Crompton Greaves shares slip after the CFO resigns"))

    def test_a_price_only_headline_has_no_story_left(self):
        phrases = match_phrases("TATAELXSI", "Tata Elxsi")
        self.assertFalse(residue("Tata Elxsi shares rally 6%", phrases).text)
        self.assertTrue(residue("Tata Elxsi wins a Rs 500 crore deal", phrases).text)


class SameStory(unittest.TestCase):
    def test_two_wordings_of_one_deal_are_the_same_story(self):
        phrases = match_phrases("TATAELXSI", "Tata Elxsi")
        one = residue("Tata Elxsi wins a Rs 500 crore deal from an European automaker", phrases)
        two = residue("Tata Elxsi bags Rs 500 crore European auto contract", phrases)
        other = residue("Tata Elxsi promoter looks to sell 2% stake", phrases)
        small = residue("Tata Elxsi wins Rs 50 crore deal", phrases)
        self.assertTrue(same_story(one, two))
        self.assertFalse(same_story(one, other))
        self.assertFalse(same_story(one, small))

    def test_a_figure_off_by_a_rounding_is_the_same_story(self):
        phrases = match_phrases("FIRSTCRY", "Brainbees Solutions")
        one = residue("FirstCry parent cuts the IPO size to Rs 632 crore", phrases)
        two = residue("FirstCry parent cuts the IPO size to Rs 631 crore", phrases)
        self.assertTrue(same_story(one, two))

    def test_the_same_event_survives_a_different_percent_and_a_longer_wording(self):
        mtar = match_phrases("MTARTECH", "MTAR Technologies")
        jumped = residue("MTAR Technologies shares jump 19 on reports of a SpaceX Bloom Energy deal", mtar)
        sky = residue("MTAR Technologies shares skyrocket 20 percent on the SpaceX Bloom Energy link", mtar)
        self.assertTrue(same_story(jumped, sky))

        meesho = match_phrases("MEESHO", "Meesho")
        short = residue("SoftBank cashes out Rs 1882 crore of Meesho, sells 1.58 pc stake", meesho)
        long = residue(
            "SoftBank arm SVF II offloads Rs 1882 crore Meesho stake in a block deal",
            meesho,
        )
        self.assertTrue(same_story(short, long))

        paras = match_phrases("PARAS", "Paras Defence")
        deal = residue(
            "Airbus partners with Paras Defence to manufacture five unmanned aerial systems in India",
            paras,
        )
        move = residue(
            "Paras Defence share price skyrockets 9 percent on the Airbus drone partnership",
            paras,
        )
        self.assertTrue(same_story(deal, move))

    def test_a_comma_does_not_split_one_amount_into_two_stories(self):
        phrases = match_phrases("HYUNDAI", "Hyundai Motor India")
        one = residue(
            "Hyundai Motor India to hike prices of select models by up to Rs 8,000 from December",
            phrases,
        )
        two = residue(
            "Hyundai Motor India to hike car prices by up to Rs 8000 from December 1",
            phrases,
        )
        self.assertTrue(same_story(one, two))

    def test_three_papers_become_one_message_and_a_different_figure_stays(self):
        items = [
            headline(
                "Tata Elxsi wins a Rs 500 crore deal from an European automaker",
                "Economic Times",
                "https://economictimes.indiatimes.com/tata-elxsi-500",
                hour=10, minute=40,
            ),
            headline(
                "Tata Elxsi bags Rs 500 crore European auto contract",
                "Mint",
                "https://www.livemint.com/tata-elxsi-500",
                hour=10, minute=48,
            ),
            headline(
                "Tata Elxsi wins a Rs 500 crore deal from an European automaker",
                "CNBC TV18",
                "https://www.cnbctv18.com/tata-elxsi-500",
                hour=10, minute=55,
            ),
            headline(
                "Tata Elxsi wins Rs 50 crore deal",
                "Business Standard",
                "https://www.business-standard.com/tata-elxsi-50",
                hour=11, minute=5,
            ),
        ]
        found = stories_for(items, "TATAELXSI", "Tata Elxsi", at(19, 15, 30), [], room=2)
        self.assertEqual(len(found), 2)
        self.assertEqual(found[0].source, "Economic Times")
        self.assertEqual(found[0].also, ("Mint", "CNBC TV18"))
        self.assertEqual(found[1].source, "Business Standard")
        self.assertEqual(found[1].also, ())
        text = format_story("TATAELXSI", found[0])
        self.assertIn("Economic Times | 20 Nov, 10:40 AM IST", text)
        self.assertIn("Also on Mint, CNBC TV18", text)
        self.assertIn("https://economictimes.indiatimes.com/tata-elxsi-500", text)
        self.assertNotIn("livemint", text)

    def test_a_reprint_is_not_sent_again(self):
        first = stories_for(
            [headline("Tata Elxsi wins a Rs 500 crore deal from an European automaker", "Economic Times", "https://economictimes.indiatimes.com/a")],
            "TATAELXSI", "Tata Elxsi", at(19, 15, 30), [], room=2,
        )
        record = {
            "symbol": "TATAELXSI",
            "url": first[0].url,
            "words": first[0].residue.text,
            "numbers": list(first[0].residue.numbers),
        }
        again = [
            headline("Tata Elxsi bags Rs 500 crore European auto contract", "Mint", "https://www.livemint.com/b", minute=50),
        ]
        self.assertEqual(
            stories_for(again, "TATAELXSI", "Tata Elxsi", at(19, 15, 30), [record], room=2),
            [],
        )

    def test_a_roundup_and_a_bare_percent_are_dropped(self):
        items = [
            headline("10 stocks rally up to 6%, Tata Elxsi leads", "Mint", "https://www.livemint.com/wrap"),
            headline("Tata Elxsi shares rally 6%", "Economic Times", "https://economictimes.indiatimes.com/echo"),
        ]
        self.assertEqual(stories_for(items, "TATAELXSI", "Tata Elxsi", at(19, 15, 30), [], room=2), [])

    def test_an_anecdote_and_a_three_name_list_are_not_sent(self):
        items = [
            headline(
                "Actor worked as a Swiggy delivery boy before the film changed his life",
                "Economic Times",
                "https://economictimes.indiatimes.com/swiggy-actor",
            ),
            headline(
                "From a Swiggy delivery partner to an AI founder",
                "NDTV Profit",
                "https://www.ndtvprofit.com/swiggy-founder",
            ),
            headline(
                "From a Swiggy delivery agent to a restaurant owner",
                "Economic Times",
                "https://economictimes.indiatimes.com/swiggy-agent",
            ),
            headline(
                "She worked at TCS, then started a business from home",
                "Economic Times",
                "https://economictimes.indiatimes.com/tcs-home",
            ),
            headline(
                "A Persistent Systems techie quit her job to start a cake business",
                "Economic Times",
                "https://economictimes.indiatimes.com/persistent-cake",
            ),
            headline(
                "She quit her engineering job at Infosys to pursue poetry",
                "Economic Times",
                "https://economictimes.indiatimes.com/infosys-poetry",
            ),
            headline(
                "A former TCS engineer became India's first woman combat pilot",
                "Economic Times",
                "https://economictimes.indiatimes.com/tcs-pilot",
            ),
            headline(
                "An actor salutes a TCS techie turned air force pilot",
                "NDTV Profit",
                "https://www.ndtvprofit.com/tcs-techie",
            ),
            headline(
                "Invest monthly in LIC: how much money can your child get by 18",
                "NDTV Profit",
                "https://www.ndtvprofit.com/lic-child",
            ),
            headline(
                "Matt Orton bets on Tech Mahindra, TCS and Infosys",
                "NDTV Profit",
                "https://www.ndtvprofit.com/techm-bets",
            ),
        ]
        roster = (
            match_phrases("SWIGGY", "Swiggy"),
            match_phrases("TECHM", "Tech Mahindra"),
            match_phrases("TCS", "Tata Consultancy Services"),
            match_phrases("INFY", "Infosys"),
        )
        self.assertEqual(
            stories_for(items, "SWIGGY", "Swiggy", at(19, 15, 30), [], room=2),
            [],
        )
        self.assertEqual(
            stories_for(items, "TECHM", "Tech Mahindra", at(19, 15, 30), [], room=2, roster=roster),
            [],
        )
        self.assertEqual(
            stories_for(items, "TCS", "Tata Consultancy Services", at(19, 15, 30), [], room=2, roster=roster),
            [],
        )
        self.assertEqual(
            stories_for(items, "INFY", "Infosys", at(19, 15, 30), [], room=2, roster=roster),
            [],
        )
        self.assertEqual(
            stories_for(items, "PERSISTENT", "Persistent Systems", at(19, 15, 30), [], room=2),
            [],
        )
        self.assertEqual(
            stories_for(items, "LICI", "Life Insurance Corporation of India", at(19, 15, 30), [], room=2),
            [],
        )
        self.assertEqual(
            len(stories_for(
                [headline(
                    "Swiggy extends its rally after appointing ex Myntra CEO Nandita Sinha to lead Instamart",
                    "NDTV Profit",
                    "https://www.ndtvprofit.com/swiggy-appoint",
                )],
                "SWIGGY",
                "Swiggy",
                at(19, 15, 30),
                [],
                room=2,
            )),
            1,
        )
        self.assertEqual(
            stories_for(
                [headline(
                    "Ex Infosys CEO Vishal Sikka's startup raises 53 million",
                    "Economic Times",
                    "https://economictimes.indiatimes.com/sikka",
                )],
                "INFY",
                "Infosys",
                at(19, 15, 30),
                [],
                room=2,
            ),
            [],
        )
        self.assertEqual(
            len(stories_for(
                [headline(
                    "Maruti Suzuki says it will contest a consumer court order on E20 fuel",
                    "Economic Times",
                    "https://economictimes.indiatimes.com/maruti-court",
                )],
                "MARUTI",
                "Maruti Suzuki",
                at(19, 15, 30),
                [],
                room=2,
            )),
            1,
        )
        self.assertEqual(
            stories_for(
                [headline(
                    "Reliance Digital did not repair a faulty display, consumer court orders a refund",
                    "Economic Times",
                    "https://economictimes.indiatimes.com/reliance-court",
                )],
                "RELIANCE",
                "Reliance Industries",
                at(19, 15, 30),
                [],
                room=2,
            ),
            [],
        )
        self.assertEqual(
            stories_for(
                [headline(
                    "Thought I was smarter than the market: a Rs 57 lakh bet on TCS and Infosys ends in a loss",
                    "NDTV Profit",
                    "https://www.ndtvprofit.com/tcs-bet",
                )],
                "TCS",
                "Tata Consultancy Services",
                at(19, 15, 30),
                [],
                room=2,
            ),
            [],
        )
        self.assertEqual(
            stories_for(
                [headline(
                    "Who is Dinesh Thakkar, the Angel One founder buying a Juhu tower in India's largest luxury home deal",
                    "Economic Times",
                    "https://economictimes.indiatimes.com/angel-home",
                )],
                "ANGELONE",
                "Angel One",
                at(19, 15, 30),
                [],
                room=2,
            ),
            [],
        )
        self.assertEqual(
            stories_for(
                [headline(
                    "Embassy Developments rallies after a residential tower deal with the Angel One founder",
                    "Economic Times",
                    "https://economictimes.indiatimes.com/angel-tower",
                )],
                "ANGELONE",
                "Angel One",
                at(19, 15, 30),
                [],
                room=2,
            ),
            [],
        )
        appointment = stories_for(
            [headline(
                "Who is Arvind Subramanian: Axis Bank appoints an additional director",
                "NDTV Profit",
                "https://www.ndtvprofit.com/axis-director",
            )],
            "AXISBANK",
            "Axis Bank",
            at(19, 15, 30),
            [],
            room=2,
        )
        self.assertEqual(len(appointment), 1)

    def test_brokerage_lists_are_not_sent(self):
        items = [
            headline(
                "Stock picks today: Physicswallah, Thermax, Adani Ports",
                "NDTV Profit",
                "https://www.ndtvprofit.com/thermax-picks",
            ),
            headline(
                "Buy, sell or hold: Canara Bank, MTAR Technologies, Infosys",
                "NDTV Profit",
                "https://www.ndtvprofit.com/mtar-hold",
            ),
            headline(
                "Crompton Greaves shares slip after CFO Kaleeswaran Arunachalam resigns",
                "NDTV Profit",
                "https://www.ndtvprofit.com/crompton-cfo",
                hour=10,
                minute=51,
            ),
        ]
        thermax = stories_for(items, "THERMAX", "Thermax", at(19, 15, 30), [], room=2)
        mtar = stories_for(items, "MTARTECH", "MTAR Technologies", at(19, 15, 30), [], room=2)
        crompton = stories_for(items, "CROMPTON", "Crompton Greaves Consumer Electricals", at(19, 15, 30), [], room=2)
        self.assertEqual(thermax, [])
        self.assertEqual(mtar, [])
        self.assertEqual(len(crompton), 1)
        self.assertIn("CFO", crompton[0].title)

    def test_papers_that_word_it_differently_still_collapse(self):
        items = [
            headline(
                "FirstCry parent Brainbees Solutions cuts Swara Baby IPO size to Rs 632 crore; files prospectus",
                "CNBC TV18",
                "https://www.cnbctv18.com/firstcry",
                hour=9,
                minute=26,
            ),
            headline(
                "FirstCry parent Brainbees Solutions says Swara Baby Products IPO cut from Rs 800 crore to Rs 631 crore",
                "Mint",
                "https://www.livemint.com/firstcry",
                hour=11,
                minute=47,
            ),
            headline(
                "FirstCry parent cuts Swara Baby Products IPO size to Rs 632 cr from Rs 800 cr",
                "Business Standard",
                "https://www.business-standard.com/firstcry",
                hour=13,
                minute=45,
            ),
            headline(
                "Swara Baby Products IPO: FirstCry parent cuts issue size to Rs 632 crore from Rs 800 crore",
                "NDTV Profit",
                "https://www.ndtvprofit.com/firstcry",
                hour=14,
                minute=54,
            ),
        ]
        found = stories_for(items, "FIRSTCRY", "Brainbees Solutions", at(19, 15, 30), [], room=2)
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0].source, "CNBC TV18")
        self.assertEqual(found[0].also, ("Mint", "Business Standard", "NDTV Profit"))

    def test_a_later_poll_keeps_a_copy_that_misses_the_first_wording(self):
        together = [
            headline(
                "FirstCry parent Brainbees Solutions cuts Swara Baby IPO size to Rs 632 crore; files prospectus",
                "CNBC TV18",
                "https://www.cnbctv18.com/firstcry",
                hour=9,
                minute=26,
            ),
            headline(
                "FirstCry parent cuts Swara Baby Products IPO size to Rs 632 cr from Rs 800 cr",
                "Business Standard",
                "https://www.business-standard.com/firstcry",
                hour=13,
                minute=45,
            ),
        ]
        sent = stories_for(together, "FIRSTCRY", "Brainbees Solutions", at(19, 15, 30), [], room=2)
        self.assertEqual(len(sent), 1)
        record = {
            "symbol": "FIRSTCRY",
            "url": sent[0].url,
            "words": sent[0].residue.text,
            "numbers": list(sent[0].residue.numbers),
            "copies": [
                {"words": copy.text, "numbers": list(copy.numbers)} for copy in sent[0].copies
            ],
            "urls": list(sent[0].copy_urls),
        }
        later = [
            headline(
                "Swara Baby Products IPO: FirstCry parent cuts issue size to Rs 632 crore from Rs 800 crore",
                "NDTV Profit",
                "https://www.ndtvprofit.com/firstcry",
                hour=14,
                minute=54,
            ),
        ]
        self.assertEqual(
            stories_for(later, "FIRSTCRY", "Brainbees Solutions", at(19, 15, 30), [record], room=2),
            [],
        )

    def test_a_later_poll_does_not_send_a_copy_that_matches_another_paper(self):
        first = [
            headline(
                "FirstCry parent cuts Swara Baby Products IPO size to Rs 632 cr from Rs 800 cr",
                "Business Standard",
                "https://www.business-standard.com/firstcry",
                hour=13,
                minute=45,
            ),
        ]
        sent = stories_for(first, "FIRSTCRY", "Brainbees Solutions", at(19, 15, 30), [], room=2)
        record = {
            "symbol": "FIRSTCRY",
            "url": sent[0].url,
            "words": sent[0].residue.text,
            "numbers": list(sent[0].residue.numbers),
            "copies": [
                {"words": copy.text, "numbers": list(copy.numbers)} for copy in sent[0].copies
            ],
        }
        later = [
            headline(
                "Swara Baby Products IPO: FirstCry parent cuts issue size to Rs 632 crore from Rs 800 crore",
                "NDTV Profit",
                "https://www.ndtvprofit.com/firstcry",
                hour=14,
                minute=54,
            ),
        ]
        self.assertEqual(
            stories_for(later, "FIRSTCRY", "Brainbees Solutions", at(19, 15, 30), [record], room=2),
            [],
        )

    def test_the_earliest_two_stories_are_the_ones_kept(self):
        items = [
            headline("Tata Elxsi wins a Rs 500 crore deal", "Economic Times", "https://et/1", hour=10),
            headline("Tata Elxsi promoter looks to sell 2% stake", "Mint", "https://mint/2", hour=12),
            headline("Tata Elxsi bags a port contract in Gujarat", "Business Standard", "https://bs/3", hour=14),
        ]
        found = stories_for(items, "TATAELXSI", "Tata Elxsi", at(19, 15, 30), [], room=2)
        self.assertEqual([item.source for item in found], ["Economic Times", "Mint"])


class WhenToSend(unittest.TestCase):
    def test_no_headline_sends_nothing(self):
        self.assertEqual(plan([], "TATAELXSI", "Tata Elxsi", at(19, 15, 30), []), [])

    def test_a_story_is_sent_when_one_is_there(self):
        items = [headline("Tata Elxsi wins a Rs 500 crore deal from an European automaker", "Economic Times", "https://economictimes.indiatimes.com/a", hour=11, minute=16)]
        actions = plan(items, "TATAELXSI", "Tata Elxsi", at(19, 15, 30), [])
        self.assertEqual([item.kind for item in actions], ["story"])

    def test_a_second_different_story_can_follow(self):
        first = stories_for(
            [headline("Tata Elxsi wins a Rs 500 crore deal from an European automaker", "Economic Times", "https://economictimes.indiatimes.com/a", hour=10)],
            "TATAELXSI", "Tata Elxsi", at(19, 15, 30), [], room=2,
        )[0]
        already = [{
            "symbol": "TATAELXSI",
            "url": first.url,
            "words": first.residue.text,
            "numbers": list(first.residue.numbers),
        }]
        later = [headline("Tata Elxsi promoter looks to sell 2% stake", "Business Standard", "https://www.business-standard.com/stake", hour=14, minute=40)]
        actions = plan(later, "TATAELXSI", "Tata Elxsi", at(19, 15, 30), already)
        self.assertEqual(len(actions), 1)
        self.assertIn("2% stake", actions[0].text)
        self.assertNotIn("500", actions[0].text)

    def test_the_window_opens_at_the_previous_close(self):
        self.assertEqual(previous_close(at(20, 11, 0)), at(19, 15, 30))
        self.assertEqual(previous_close(at(23, 10, 0)), at(20, 15, 30))


class Parsing(unittest.TestCase):
    def test_a_news_sitemap_keeps_the_headline_and_the_clock(self):
        payload = """<?xml version="1.0" encoding="UTF-8"?>
        <urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"
                xmlns:news="http://www.google.com/schemas/sitemap-news/0.9">
          <url>
            <loc>https://economictimes.indiatimes.com/markets/tata-elxsi-deal</loc>
            <news:news>
              <news:publication_date>2026-11-20T10:40:00+05:30</news:publication_date>
              <news:title>Tata Elxsi wins a Rs 500 crore deal</news:title>
            </news:news>
          </url>
        </urlset>
        """
        title, link, published = _sitemap_entries(payload)[0]
        self.assertEqual(title, "Tata Elxsi wins a Rs 500 crore deal")
        self.assertTrue(link.endswith("tata-elxsi-deal"))
        self.assertEqual(published, at(20, 10, 40))

    def test_an_rss_item_is_read(self):
        payload = """<?xml version="1.0"?>
        <rss><channel>
          <item>
            <title>Tata Elxsi bags Rs 500 crore contract</title>
            <link>https://www.livemint.com/companies/tata-elxsi</link>
            <pubDate>Fri, 20 Nov 2026 10:48:00 +0530</pubDate>
          </item>
        </channel></rss>
        """
        title, link, published = _rss_entries(payload)[0]
        self.assertEqual(title, "Tata Elxsi bags Rs 500 crore contract")
        self.assertEqual(published, at(20, 10, 48))
        self.assertTrue(link.startswith("https://www.livemint.com/"))


class State(unittest.TestCase):
    def setUp(self):
        self.path = Path(__file__).resolve().parent / "_news_state.json"
        self.path.unlink(missing_ok=True)

    def tearDown(self):
        self.path.unlink(missing_ok=True)

    def test_waiting_is_remembered_and_a_new_day_clears_it(self):
        log = AlertLog(path=self.path)
        log.start_day(datetime.date(2026, 11, 20))
        log.shared.append("TATAELXSI")
        log.note_news("TATAELXSI", at(20, 11, 1))
        log.news_sent.append({"symbol": "TATAELXSI", "url": "https://example.test/a", "words": "deal", "numbers": ["500"]})
        log.save()
        reopened = AlertLog(path=self.path)
        self.assertEqual(reopened.shared, ["TATAELXSI"])
        self.assertEqual(reopened.symbols_awaiting_news(), ["TATAELXSI"])
        self.assertEqual(reopened.news_count("TATAELXSI"), 1)
        reopened.start_day(datetime.date(2026, 11, 23))
        self.assertEqual(reopened.shared, [])
        self.assertEqual(reopened.news_wait, {})
        self.assertEqual(reopened.news_sent, [])

    def test_an_old_state_file_without_news_still_opens(self):
        self.path.write_text('{"day": "2026-11-20", "shared": ["TATAELXSI"]}', encoding="utf-8")
        log = AlertLog(path=self.path)
        self.assertEqual(log.shared, ["TATAELXSI"])
        self.assertEqual(log.news_wait, {})
        self.assertEqual(log.symbols_awaiting_news(), [])


class DispatchLeavesShareholdingAlone(unittest.TestCase):
    def test_news_is_not_fetched_until_a_name_is_waiting(self):
        from alerts import worker

        calls = []
        original = worker.news.fetch_headlines
        worker.news.fetch_headlines = lambda now=None: calls.append(now) or []
        try:
            log = AlertLog(path=Path("nonexistent-news"))
            log.day = "2026-11-20"
            worker._dispatch_news(log, {}, at(20, 11, 1), dry_run=True)
            self.assertEqual(calls, [])
            log.note_news("TATAELXSI", at(20, 11, 1))
            worker._dispatch_news(
                log,
                {"TATAELXSI": TATA},
                at(20, 11, 1),
                dry_run=True,
            )
            self.assertEqual(len(calls), 1)
            self.assertEqual(log.shared, [])
        finally:
            worker.news.fetch_headlines = original


if __name__ == "__main__":
    unittest.main(verbosity=2)
