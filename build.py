#!/usr/bin/env python3
"""Build creditunionreviewer.com static site: data/*.json + templates/ -> dist/.

Deployment tokens like {{GA4_ID}} are passed through literally so they can be
replaced post-build (sed or deploy script). See README.md.
"""
import json
import shutil
from datetime import date
from pathlib import Path

from jinja2 import Environment, FileSystemLoader

ROOT = Path(__file__).parent
DIST = ROOT / "dist"
BASE_URL = "https://creditunionreviewer.com"

# --- Freshness architecture (mirrors onlinebankreview.com) ---
# Public freshness signals come from data/meta.json (verified_date), NEVER the build date.
# The real build date is used ONLY for the ?v= cache-buster on static assets.
_META = json.loads((ROOT / "data" / "meta.json").read_text())
VERIFIED_DATE = _META["verified_date"]              # drives stamp, dateModified, lastmod
AFFILIATE_MODE = bool(_META.get("affiliate_mode", False))
UPDATE_FREQUENCY = _META.get("update_frequency", "")
# Site settings live in meta.json and are filled in where present, omitted where
# blank. Never emitted as {{PLACEHOLDER}} tokens (the deploy safety check rejects those).
GA4_ID = _META.get("ga4_id", "")
GSC_TOKEN = _META.get("gsc_token", "")
BING_TOKEN = _META.get("bing_token", "")
FORM_ACTION = _META.get("form_action", "")
ADSENSE_CLIENT = _META.get("adsense_client", "")
BUILD_VERSION = date.today().strftime("%Y%m%d")     # cache-buster only
TODAY = date.today().isoformat()
YEAR = date.today().year                          # rolls page titles over at the first build of a new year                    # for date-expiry exclusion

AFFILIATES = json.loads((ROOT / "data" / "affiliates.json").read_text())["offers"]
# Single source of truth for every outbound "Visit / Open account" link (all 100
# CUs + bank_alt). Swap a value for a tracking URL after affiliate approval.
LINKS = json.loads((ROOT / "data" / "links.json").read_text())["links"]
# Outbound link rel follows affiliate_mode (see CLAUDE.md): while affiliate_mode is
# false no link is paid, so "sponsored" would be inaccurate.
OUTBOUND_REL = "nofollow sponsored noopener" if AFFILIATE_MODE else "nofollow noopener"


def _active(expires):
    """True if an item with this 'expires' (YYYY-MM-DD or None) is still live today."""
    return (not expires) or (str(expires) >= TODAY)

STATE_NAMES = {
    "AL": "Alabama", "AK": "Alaska", "AZ": "Arizona", "AR": "Arkansas",
    "CA": "California", "CO": "Colorado", "CT": "Connecticut", "DE": "Delaware",
    "FL": "Florida", "GA": "Georgia", "HI": "Hawaii", "ID": "Idaho",
    "IL": "Illinois", "IN": "Indiana", "IA": "Iowa", "KS": "Kansas",
    "KY": "Kentucky", "LA": "Louisiana", "ME": "Maine", "MD": "Maryland",
    "MA": "Massachusetts", "MI": "Michigan", "MN": "Minnesota", "MS": "Mississippi",
    "MO": "Missouri", "MT": "Montana", "NE": "Nebraska", "NV": "Nevada",
    "NH": "New Hampshire", "NJ": "New Jersey", "NM": "New Mexico", "NY": "New York",
    "NC": "North Carolina", "ND": "North Dakota", "OH": "Ohio", "OK": "Oklahoma",
    "OR": "Oregon", "PA": "Pennsylvania", "RI": "Rhode Island", "SC": "South Carolina",
    "SD": "South Dakota", "TN": "Tennessee", "TX": "Texas", "UT": "Utah",
    "VT": "Vermont", "VA": "Virginia", "WA": "Washington", "WV": "West Virginia",
    "WI": "Wisconsin", "WY": "Wyoming",
}

# Real site settings (from meta.json). Templates fill these where set and omit
# the surrounding markup where blank — no literal {{TOKEN}} ever reaches dist/.
TOKENS = {
    "GA4_ID": GA4_ID,
    "GSC_TOKEN": GSC_TOKEN,
    "BING_TOKEN": BING_TOKEN,
    "FORM_ACTION": FORM_ACTION,
    "ADSENSE_CLIENT": ADSENSE_CLIENT,
}


def _cta(key, brand, tagline, points, btn, disclosure=True):
    """Render a styled CTA. Link + rel follow affiliate seasoning rules:
       - affiliate_mode False  -> public url, rel='nofollow noopener'
       - affiliate_mode True   -> affiliate_url, rel='nofollow sponsored noopener'
         (falls back to public url + non-sponsored rel if affiliate_url missing)
       An optional dated bonus is shown only while not expired."""
    # Outbound URL comes from links.json (single config); swap there post-approval.
    offer = AFFILIATES.get(key, {})
    href = LINKS.get(key) or offer.get("url") or "/"
    rel = OUTBOUND_REL
    target = ' target="_blank"' if href.startswith("http") else ""

    bonus = offer.get("bonus")
    bonus_html = ""
    if bonus and _active(offer.get("bonus_expires")):
        bonus_html = f'<p class="cta-bonus">{bonus}</p>'

    lis = "".join(f"<li>{p}</li>" for p in points)
    fine = (
        '<p class="cta-fine">We may earn a commission if you open an account through '
        f'this link, at no cost to you. <a href="{BASE_URL}/how-we-make-money/">How we make money</a>.</p>'
        if disclosure else ""
    )
    return (
        '<div class="cta-card">'
        f'<div class="cta-head"><span class="cta-brand">{brand}</span>'
        '<span class="cta-disc">Advertiser disclosure</span></div>'
        f'<p class="cta-tagline">{tagline}</p>'
        f"{bonus_html}"
        f'<ul class="cta-points">{lis}</ul>'
        f'<a class="btn btn-primary cta-btn" href="{href}" rel="{rel}"{target}>{btn}</a>'
        f"{fine}</div>"
    )


CTAS = {
    "cta_penfed": _cta(
        "penfed", "PenFed Credit Union",
        "Open to anyone in the U.S., with consistently competitive certificate and mortgage rates.",
        ["Membership open to everyone, no military tie required",
         "Strong CD and mortgage rates", "Federally insured by the NCUA"],
        "See PenFed rates &rarr;"),
    "cta_alliant": _cta(
        "alliant", "Alliant Credit Union",
        "A digital-first credit union with a high everyday savings rate and no monthly fees.",
        ["High-rate savings, fully online", "No monthly maintenance fees",
         "Anyone can join via the Alliant Credit Union Foundation; Alliant pays the $5 fee"],
        "Open an Alliant account &rarr;"),
    "cta_consumers": _cta(
        "consumers", "Consumers Credit Union",
        "Home of one of the highest rewards-checking rates around, open to anyone nationwide.",
        ["High-APY rewards checking (conditions apply)", "Open to anyone in the U.S.",
         "Federally insured by the NCUA"],
        "Open Consumers rewards checking &rarr;"),
    "cta_bank_alt": _cta(
        "bank_alt", "Online bank alternatives",
        "Can't join a credit union, or want to compare? Top online banks pay competitive rates with no membership step.",
        ["No membership or eligibility requirements", "High-yield savings that rivals the best CUs",
         "FDIC insured up to $250,000"],
        "Compare online bank offers &rarr;", disclosure=False),
}

CATEGORIES = [
    {"key": "cd-rates", "slug": "best-credit-union-cd-rates", "rate_col": "cd_12", "rate_col_label": "12-mo CD APY",
     "h1": f"Best Credit Union CD Rates of {YEAR}",
     "card_title": "Best CD Rates", "product_field": "cds", "product_label": "Certificates",
     "card_blurb": "Credit unions with the strongest share-certificate rates.",
     "lede": "Credit union certificates (CDs) routinely out-yield bank CDs. These are the credit unions whose certificate rates and laddering options stand out — several open to anyone in the US.",
     "alt_heading": "Prefer an online bank CD?", "alt_body": "Online banks compete hard on CD rates and skip the membership step entirely:",
     "method": "We weight certificate APYs across common terms against national averages, favoring institutions with consistent rates rather than one-off promos, and reward easy membership."},
    {"key": "auto-loans", "slug": "best-credit-union-auto-loans", "rate_col": "auto_new_apr", "rate_col_label": "New auto APR",
     "h1": f"Best Credit Unions for Auto Loans ({YEAR})",
     "card_title": "Best Auto Loans", "product_field": "loans", "product_label": "Lending",
     "card_blurb": "The lowest-rate, most borrower-friendly auto lenders.",
     "lede": "Auto loans are the classic credit union advantage — federal credit unions also cap most loan rates at 18%. These lenders consistently price below the market on new and used cars.",
     "alt_heading": "Shopping rates broadly?", "alt_body": "It's worth comparing an online lender alongside these credit unions:",
     "method": "We compare new- and used-auto APRs against market averages, factor in pre-approval flexibility and refinance options, and reward broad membership access."},
    {"key": "checking", "slug": "best-credit-union-checking-accounts", "rate_col": "checking_apy", "rate_col_label": "Checking APY",
     "h1": f"Best Credit Union Checking Accounts of {YEAR}",
     "card_title": "Best Checking", "product_field": "checking", "product_label": "Checking",
     "card_blurb": "Free checking and high-yield rewards checking picks.",
     "lede": "From unconditionally free checking to rewards accounts paying eye-catching APYs on balances, these credit union checking accounts beat what most banks offer.",
     "alt_heading": "Want a no-membership option?", "alt_body": "Several online checking accounts pay competitive rates with no eligibility step:",
     "method": "We score monthly fees, minimum balances, ATM access and rebates, and rewards-checking APYs (and their hoop requirements), favoring genuinely free accounts."},
    {"key": "savings", "slug": "best-credit-union-savings-accounts", "rate_col": "savings_apy", "rate_col_label": "Savings APY",
     "h1": f"Best Credit Union Savings & Money Market Accounts ({YEAR})",
     "card_title": "Best Savings", "product_field": "savings", "product_label": "Savings",
     "card_blurb": "Top high-yield savings and money market picks.",
     "lede": "These credit unions pay savings and money market rates that compete with the best online banks — and several let anyone join.",
     "alt_heading": "Compare with online high-yield savings", "alt_body": "The top online savings accounts are strong benchmarks to compare against:",
     "method": "We rank by savings and money market APYs relative to national averages, penalize balance caps and hoops, and reward open membership."},
    {"key": "mortgages", "slug": "best-credit-unions-for-mortgages",
     "h1": f"Best Credit Unions for Mortgages & Home Loans ({YEAR})",
     "card_title": "Best for Mortgages", "product_field": "loans", "product_label": "Lending",
     "card_blurb": "Strong mortgage lenders, including first-time-buyer programs.",
     "lede": "Many credit unions are major local mortgage lenders with lower fees and first-time-buyer programs. These stand out for home lending.",
     "alt_heading": "Comparing lenders?", "alt_body": "Always get at least one outside quote when shopping a mortgage:",
     "method": "We look at mortgage product breadth, first-time-buyer and no-PMI programs, local lending reputation, and closing-cost competitiveness."},
    {"key": "beginners", "slug": "best-credit-unions-for-beginners",
     "h1": f"Best Credit Unions for Beginners & First Accounts ({YEAR})",
     "card_title": "Best for Beginners", "product_field": None, "product_label": "",
     "card_blurb": "Easy to join, easy to start a savings habit.",
     "lede": "New to credit unions or opening a first real account? These are the easiest to join and the friendliest for building a savings habit, with low minimums and simple products.",
     "alt_heading": "Want zero membership steps?", "alt_body": "A no-frills online bank account is another easy starting point:",
     "method": "We favor low or no minimums, simple fee-free products, strong apps, and the easiest possible membership paths."},
    {"key": "nationwide", "slug": "best-nationwide-credit-unions",
     "h1": f"Best Nationwide Credit Unions Anyone Can Join ({YEAR})",
     "card_title": "Best Nationwide", "product_field": None, "product_label": "",
     "card_blurb": "Top picks open to every American, ranked.",
     "lede": "If you want a great credit union without a location or employer requirement, start here: the strongest nationally available credit unions, all open to anyone in the US.",
     "alt_heading": "Or skip membership entirely", "alt_body": "Online banks have no membership requirement at all:",
     "method": "Among credit unions anyone can join, we rank on rates, fees, product breadth, and digital experience."},
    {"key": "small-business", "slug": "best-credit-unions-for-small-business",
     "h1": f"Best Credit Unions for Small Business ({YEAR})",
     "card_title": "Best for Small Business", "product_field": None, "product_label": "",
     "card_blurb": "Business checking, lending, and merchant services.",
     "lede": "Credit unions can be a low-fee home for a small business's banking and borrowing. These offer the strongest business products.",
     "alt_heading": "Bigger commercial needs?", "alt_body": "Larger treasury or commercial needs may be better served elsewhere — compare options:",
     "method": "We weight business checking fees, business lending and SBA participation, merchant services, and membership eligibility for business owners."},
]

MATCHUPS = [
    {"a": "navy-federal", "b": "penfed", "hint": "Military giant vs the open-membership rate leader",
     "intro": "Two of the biggest names in credit unions — but only one will let just anyone join. Navy Federal is the largest US credit union and a military institution; PenFed pairs strong rates with membership open to everyone.",
     "pick_a": "you, a family member, or a household member has a military or Department of Defense connection. Navy Federal's member benefits, branch network on and near bases, and military-friendly lending are hard to beat for the armed forces community.",
     "pick_b": "you don't have a military tie. PenFed accepts anyone in the US, and its certificate and mortgage rates are consistently competitive — making it the obvious pick for civilians who can't get into Navy Federal.",
     "bottom_line": "If you qualify for Navy Federal, it's one of the best all-around credit unions in the country and worth joining. If you don't have a military connection, PenFed gives you most of the same big-CU advantages with no eligibility hurdle. For many people the choice is simply decided by whether they can get into Navy Federal at all.",
     "faqs": [
        {"q": "Can anyone join Navy Federal?", "a": "No. Navy Federal requires a connection to the armed forces, DoD, or a family/household member who is already eligible. If you don't have that tie, PenFed is the closer open-membership alternative."},
        {"q": "Is PenFed as good as Navy Federal?", "a": "For civilians, effectively yes — PenFed offers competitive rates and full-service products to anyone in the US. Navy Federal has a larger member-benefit ecosystem geared to the military community."}]},
    {"a": "penfed", "b": "alliant", "hint": "Two big nationwide, anyone-can-join picks",
     "intro": "PenFed and Alliant are the two credit unions most often recommended to people who want a great institution without an employer or location requirement. Both let anyone in the US join.",
     "pick_a": "you want a broad product lineup, including mortgages and a full loan menu, plus a physical branch presence in some areas. PenFed is the more traditional full-service option.",
     "pick_b": "you bank entirely online and want a clean digital experience with a consistently high savings rate and no monthly fees. Alliant is built digital-first.",
     "bottom_line": "Both are excellent and both are open to everyone, so you can't go wrong. PenFed leans full-service, with a broad loan lineup; Alliant is the slicker digital-only choice for savers. Many people who chase rates simply join both.",
     "faqs": [
        {"q": "Is Alliant or PenFed easier to join?", "a": "Both are easy and open to anyone in the US. Alliant lets you join through the Alliant Credit Union Foundation and pays the one-time $5 Foundation fee for you; PenFed lets you join by opening a savings account. Neither requires an employer or location tie."},
        {"q": "Which has better rates, PenFed or Alliant?", "a": "It varies by product and changes often. Alliant is known for a strong everyday savings rate, and at our latest check its standard certificates also paid more than PenFed's. PenFed offers the broader loan lineup. Compare current rates before deciding."}]},
    {"a": "alliant", "b": "first-tech", "hint": "Two digital-first lenders open to anyone",
     "intro": "Alliant and First Tech are both modern, largely digital credit unions that anyone in the US can join. They appeal to the same tech-comfortable saver.",
     "pick_a": "your priority is a high-yield savings rate and a simple, fee-free digital setup. Alliant keeps things lean and rate-forward.",
     "pick_b": "you want a broader lending lineup and a credit union with deep ties to the tech industry. First Tech offers a wider range of loans and specialty products.",
     "bottom_line": "Alliant edges out for pure savers who want a top rate with minimal fuss; First Tech is the stronger all-rounder if you also want financing options. Both are easy to join nationwide, so eligibility won't decide it.",
     "faqs": [
        {"q": "Can anyone join First Tech?", "a": "Yes. First Tech offers membership to anyone in the US, including through associations open to the public, so a tech-industry job isn't required."},
        {"q": "Which is better for savings?", "a": "Alliant is more known for a consistently high everyday savings rate, but compare current APYs since both adjust over time."}]},
    {"a": "penfed", "b": "navy-federal", "hint": "", "skip": True},  # dedupe guard, removed below
    {"a": "alliant", "b": "consumers", "hint": "Rate optimizers: top savings vs top checking",
     "intro": "Both Alliant and Consumers Credit Union are favorites of rate optimizers who'll cross state lines (virtually) for yield. Both are open to anyone in the US.",
     "pick_a": "you want a strong, low-maintenance savings rate without jumping through monthly hoops. Alliant rewards simplicity.",
     "pick_b": "you're willing to meet monthly requirements for one of the highest rewards-checking rates around. Consumers' rewards checking can pay well above a typical savings account if you hit the criteria.",
     "bottom_line": "Alliant suits set-and-forget savers; Consumers rewards people who'll actively meet rewards-checking requirements every month. If you reliably use a debit card and read the fine print, Consumers can out-earn a savings account — otherwise Alliant is simpler.",
     "faqs": [
        {"q": "How does rewards checking work at Consumers?", "a": "You earn a high APY on balances up to a cap if you meet monthly conditions like a set number of debit transactions, direct deposit, and e-statements. Miss them and the rate drops for that cycle."},
        {"q": "Can anyone join Consumers Credit Union?", "a": "Yes — anyone in the US can join, typically via a small one-time membership/association step handled at account opening."}]},
    {"a": "penfed", "b": "dcu", "hint": "Open-membership all-rounders for everyday banking",
     "intro": "PenFed and DCU (Digital Federal Credit Union, a division of First Tech since their January 2026 merger) are both open to anyone in the US and both make solid everyday banking homes. They're commonly cross-shopped by people starting fresh.",
     "pick_a": "you want stronger certificate and mortgage rates and a somewhat larger footprint. PenFed leans rate-competitive on big-ticket products.",
     "pick_b": "you're building a savings habit or financing a car and want a beginner-friendly setup. DCU is known for accessible products and a starter-friendly savings account.",
     "bottom_line": "PenFed is the better pick if certificates or a mortgage are on your radar; DCU shines for everyday banking and first-time savers. Both are genuinely open to everyone, so join whichever fits your near-term goal — or both.",
     "faqs": [
        {"q": "Can anyone join DCU?", "a": "Yes. DCU offers membership to anyone in the US through participating organizations you can join at account opening, so no specific employer is required."},
        {"q": "Which is better for a car loan?", "a": "Both are competitive; DCU is a popular auto lender and PenFed also prices well. Get pre-approved at both and compare the APR."}]},
    {"a": "bethpage", "b": "alliant", "hint": "Nationwide rate shoppers' favorites",
     "intro": "FourLeaf (formerly Bethpage Federal Credit Union) and Alliant both attract nationwide rate shoppers. FourLeaf is a large New York-based credit union with broad membership; Alliant is digital-first and open to all.",
     "pick_a": "you want frequently competitive CD specials and a credit union that still maintains a meaningful branch presence (on Long Island) alongside nationwide membership.",
     "pick_b": "you prefer a fully digital experience centered on a strong savings rate and no fees.",
     "bottom_line": "FourLeaf tends to win for CD shoppers and those who like having branches somewhere; Alliant wins for digital-only savers. Both accept members nationwide, so it comes down to product fit.",
     "faqs": [
        {"q": "Can anyone join FourLeaf (Bethpage)?", "a": "Yes — FourLeaf offers membership to anyone in the US by opening a $5 savings account, with no New York residency requirement."},
        {"q": "Which has better CD rates?", "a": "FourLeaf is known for aggressive CD specials, but rates change frequently — check both before locking in."}]},
    {"a": "connexus", "b": "alliant", "hint": "Nationwide rate maximizers with larger balances",
     "intro": "Connexus and Alliant are both open-to-anyone credit unions popular with people optimizing for yield. Connexus is known for high-balance rewards checking and CDs.",
     "pick_a": "you carry a larger checking balance and will meet rewards-checking requirements — Connexus rewards that with a high rate on a sizable balance cap.",
     "pick_b": "you want a simpler high-yield savings setup without monthly conditions.",
     "bottom_line": "Connexus pays off for engaged users with bigger balances who'll meet monthly criteria; Alliant is the lower-effort choice. Both join nationwide, so pick based on how hands-on you want to be.",
     "faqs": [
        {"q": "Is Connexus open to everyone?", "a": "Yes. Anyone in the US can join Connexus, typically through a one-time association membership handled during signup."},
        {"q": "Which is less work?", "a": "Alliant — its savings rate doesn't require monthly debit-card or direct-deposit conditions the way rewards checking does."}]},
    {"a": "navy-federal", "b": "secu-north-carolina", "hint": "Two of the largest, most-loved credit unions",
     "intro": "Navy Federal and SECU (State Employees' Credit Union of North Carolina) are two of the largest and most highly regarded credit unions in America — but they serve very different fields of membership.",
     "pick_a": "you have a military or DoD connection. Navy Federal's nationwide military focus and benefits are tailored to that community.",
     "pick_b": "you're a North Carolina state employee or family member. SECU is famous for low fees, member-first culture, and a dense branch network across North Carolina.",
     "bottom_line": "These rarely actually compete for the same person — eligibility usually decides it. Both are model credit unions; if you qualify for either, it's an easy yes. If you qualify for neither, see our anyone-can-join list.",
     "faqs": [
        {"q": "Can anyone join SECU North Carolina?", "a": "No. SECU serves North Carolina state employees, certain public workers, and their family members. It is not open to the general public."},
        {"q": "Which has lower fees?", "a": "SECU is renowned for an exceptionally low-fee, member-first approach. Navy Federal is also competitive, with benefits geared to the military community."}]},
    {"a": "becu", "b": "schoolsfirst", "hint": "West Coast giants compared",
     "intro": "BECU (Washington) and SchoolsFirst (California) are two of the largest credit unions on the West Coast, each dominant in its home state.",
     "pick_a": "you live or work in Washington (or parts of the Pacific Northwest). BECU offers free checking, broad community membership, and a large local network.",
     "pick_b": "you're a California school employee or family member. SchoolsFirst is built around the education community and consistently rates highly for service.",
     "bottom_line": "Geography and eligibility decide this one: BECU for the Pacific Northwest, SchoolsFirst for California educators. Both are top-tier within their fields of membership.",
     "faqs": [
        {"q": "Can anyone join BECU?", "a": "Largely yes for Washington-state residents and some neighboring areas — BECU has a broad community charter, though it isn't a nationwide anyone-can-join credit union."},
        {"q": "Who can join SchoolsFirst?", "a": "School employees in California and their family members. It's not open to the general public."}]},
    {"a": "lake-michigan", "b": "consumers", "hint": "Rewards-checking heavyweights",
     "intro": "Lake Michigan Credit Union and Consumers Credit Union are both known for high-yield rewards checking and both accept members nationwide. This is the matchup for rate-chasers who want yield on their checking balance.",
     "pick_a": "you want a high rewards-checking rate from a large, full-service credit union with a strong Midwest branch presence. Lake Michigan's Max Checking is a long-time favorite.",
     "pick_b": "you want one of the highest rewards-checking rates available and will meet the monthly requirements. Consumers is aggressive on rate.",
     "bottom_line": "Both can out-earn a savings account if you meet the monthly criteria. Compare the current rate, balance caps, and exact requirements — they shift over time — and pick whichever pays more on your typical balance. Both join nationwide.",
     "faqs": [
        {"q": "Can I join Lake Michigan Credit Union from any state?", "a": "Yes — anyone in the US can join via a small one-time donation to its associated foundation, handled at account opening."},
        {"q": "What's the catch with rewards checking?", "a": "You only earn the headline rate if you meet monthly conditions (debit transactions, direct deposit, e-statements) and only up to a balance cap. Above the cap, the rate drops sharply."}]},
    {"a": "first-tech", "b": "penfed", "hint": "Open-membership lenders head to head",
     "intro": "First Tech and PenFed are both open to anyone in the US and both offer full lending lineups. They're a common cross-shop for people who want financing plus solid deposit rates.",
     "pick_a": "you want a wide range of loans and a tech-industry-rooted credit union with specialty products and a modern digital stack.",
     "pick_b": "you want strong certificate and mortgage rates from a large, established institution with some branch access.",
     "bottom_line": "PenFed tends to lead on certificate and mortgage rates; First Tech offers broader lending variety and a polished digital experience. Both are open to everyone, so let your specific product need break the tie.",
     "faqs": [
        {"q": "Do I need a tech job to join First Tech?", "a": "No. Despite the name, First Tech is open to anyone in the US through qualifying associations you can join at signup."},
        {"q": "Which is better for a mortgage?", "a": "PenFed is frequently competitive on mortgage rates; First Tech also lends broadly. Compare Loan Estimates from both."}]},
]

GLOSSARY = [
    ("share-account", "Share account", "A credit union's basic savings account. The small balance in it (often $5) represents your ownership 'share' in the cooperative. Functionally it works like a bank savings account and is NCUA insured."),
    ("share-draft", "Share draft account", "The credit union term for a checking account. 'Share draft' is the technical name; most credit unions just call it checking."),
    ("dividend", "Dividend", "What a credit union calls the interest it pays on deposits. Because members are owners, earnings are distributed as dividends rather than 'interest,' though the practical effect is the same."),
    ("field-of-membership", "Field of membership", "The group of people a credit union is legally allowed to serve, defined in its charter — based on employer, community (geographic area), or association. You must fall within it to join."),
    ("ncua", "NCUA", "The National Credit Union Administration, the federal agency that charters and regulates federal credit unions and runs the insurance fund that protects member deposits up to $250,000."),
    ("ncusif", "NCUSIF", "The National Credit Union Share Insurance Fund — the NCUA-managed fund, backed by the full faith and credit of the US government, that insures deposits at federally insured credit unions."),
    ("share-certificate", "Share certificate", "A credit union's version of a certificate of deposit (CD). You commit funds for a set term in exchange for a fixed dividend rate; early withdrawal usually forfeits some earnings."),
    ("co-op-network", "CO-OP / shared branching", "Cooperative networks that let credit union members use thousands of other credit unions' branches and ATMs nationwide as if they were their own — offsetting smaller individual branch networks."),
    ("rewards-checking", "Rewards checking", "A checking account paying a high APY on balances up to a cap, provided you meet monthly requirements such as a minimum number of debit transactions, direct deposit, and electronic statements."),
    ("charter", "Charter (federal vs state)", "The license under which a credit union operates. Federal charters are regulated by the NCUA; state charters by a state regulator. Both are typically NCUA insured."),
    ("membership-share", "Membership share", "The small required deposit (commonly $5) that establishes and maintains your ownership stake. It usually must stay in your account while you're a member."),
    ("not-for-profit", "Not-for-profit cooperative", "A credit union's structure: owned by members rather than shareholders, returning earnings to members through better rates and lower fees instead of paying outside investors."),
    ("apy", "APY", "Annual Percentage Yield — the real rate of return on a deposit account over a year, including compounding. Use it to compare savings, money market, and certificate offers."),
    ("apr", "APR", "Annual Percentage Rate — the yearly cost of borrowing, including certain fees. Use it to compare loans and credit cards across lenders."),
    ("loan-rate-cap", "Loan rate cap (18%)", "A federal rule capping the interest rate federal credit unions can charge on most loans (currently 18%), a consumer protection banks aren't subject to."),
    ("chexsystems", "ChexSystems", "A reporting system many institutions check when you open a deposit account, tracking prior account closures and overdrafts. A review here doesn't affect your credit score."),
]

env = Environment(loader=FileSystemLoader(ROOT / "templates"), autoescape=False)
env.globals["year"] = YEAR

data = json.loads((ROOT / "data" / "creditunions.json").read_text())
CUS = data["credit_unions"]
META = data["meta"]
FULL = [c for c in CUS if c["tier"] == "full"]
ACJ = [c for c in CUS if c["fom"]["anyone_can_join"]]

# Separate rates data layer (updated on its own cadence).
RATES_DATA = json.loads((ROOT / "data" / "rates.json").read_text())
RATES = RATES_DATA["rates"]
RATES_AS_OF = RATES_DATA["meta"]["as_of"]
RATES_DISCLAIMER = RATES_DATA["meta"]["disclaimer"]
for c in CUS:
    c["rates"] = RATES.get(c["slug"])
RATED = [c for c in CUS if c["rates"]]
# Lowest representative new-auto APR among rated CUs, for the calculator default.
CALC_DEFAULT_APR = min((c["rates"]["auto_new_apr"] for c in RATED if c["rates"].get("auto_new_apr") is not None
                        and "auto_new_apr" not in (c["rates"].get("unverified_fields") or [])), default=5.49)
MTG_DEFAULT_APR = min((c["rates"]["mortgage_30_apr"] for c in RATED if c["rates"].get("mortgage_30_apr") is not None
                       and "mortgage_30_apr" not in (c["rates"].get("unverified_fields") or [])), default=6.50)

# Rate history layer -> per-CU series + sparkline + trend arrows.
HIST = json.loads((ROOT / "data" / "rate_history.json").read_text())
HIST_SNAPS = HIST["snapshots"]
HIST_TRACKED = HIST["meta"]["tracked_fields"]


def _sparkline(series, lower_is_better=False, w=88, h=24, pad=3):
    """Tiny inline SVG sparkline from a numeric series."""
    if not series or len(series) < 2:
        return ""
    lo, hi = min(series), max(series)
    rng = (hi - lo) or 1
    n = len(series)
    pts = []
    for i, v in enumerate(series):
        x = pad + i * (w - 2 * pad) / (n - 1)
        y = h - pad - (v - lo) / rng * (h - 2 * pad)
        pts.append(f"{x:.1f},{y:.1f}")
    last_up = series[-1] >= series[0]
    good = (not last_up) if lower_is_better else last_up
    color = "#2f8d4e" if good else "#c2592b"
    cx, cy = pts[-1].split(",")
    return (
        f'<svg class="spark" viewBox="0 0 {w} {h}" width="{w}" height="{h}" '
        f'role="img" aria-hidden="true">'
        f'<polyline fill="none" stroke="{color}" stroke-width="1.6" '
        f'stroke-linecap="round" stroke-linejoin="round" points="{" ".join(pts)}"/>'
        f'<circle cx="{cx}" cy="{cy}" r="2" fill="{color}"/></svg>'
    )


def _trend(series, lower_is_better=False):
    """Arrow + delta vs the previous snapshot."""
    if not series or len(series) < 2:
        return ""
    delta = series[-1] - series[-2]
    if abs(delta) < 0.005:
        return '<span class="trend trend-flat" title="No change">→</span>'
    up = delta > 0
    good = (not up) if lower_is_better else up
    cls = "trend-up" if good else "trend-down"
    arrow = "▲" if up else "▼"
    return f'<span class="trend {cls}" title="{delta:+.2f} vs prior">{arrow} {abs(delta):.2f}</span>'


for c in RATED:
    series = {}
    for f in HIST_TRACKED:
        vals = [s["rates"].get(c["slug"], {}).get(f) for s in HIST_SNAPS]
        vals = [v for v in vals if v is not None]
        if c["rates"].get(f) is not None:
            vals.append(c["rates"][f])  # current point
        series[f] = vals
    lower = {"auto_new_apr"}
    c["rate_series"] = series
    c["spark"] = {f: _sparkline(series[f], f in lower) for f in HIST_TRACKED}
    c["trend"] = {f: _trend(series[f], f in lower) for f in HIST_TRACKED}

# Ratings layer -> weighted overall + star SVG + factor breakdown.
RATINGS_DATA = json.loads((ROOT / "data" / "ratings.json").read_text())
RATINGS = RATINGS_DATA["ratings"]
RATING_WEIGHTS = RATINGS_DATA["meta"]["weights"]
RATING_LABELS = RATINGS_DATA["meta"]["factor_labels"]


def _rating_word(score):
    if score >= 4.5:
        return "Excellent"
    if score >= 4.0:
        return "Very good"
    if score >= 3.5:
        return "Good"
    return "Fair"


def _stars(score, w=96, h=18):
    """Fractional star row as inline SVG (gold fill clipped to score/5)."""
    star = ("m9 1 2.36 4.78 5.28.77-3.82 3.72.9 5.25L9 13.9 4.28 16.3l.9-5.25"
            "L1.36 7.33l5.28-.77z")
    sw = w / 5
    pct = max(0.0, min(1.0, score / 5.0)) * w
    gray = "".join(
        f'<path transform="translate({i*sw},0) scale({sw/18:.4f})" d="{star}" fill="#dcd3c2"/>'
        for i in range(5))
    gold = "".join(
        f'<path transform="translate({i*sw},0) scale({sw/18:.4f})" d="{star}" fill="#d9a441"/>'
        for i in range(5))
    return (
        f'<svg class="stars" viewBox="0 0 {w} {h}" width="{w}" height="{h}" '
        f'role="img" aria-label="{score} out of 5 stars">{gray}'
        f'<clipPath id="c{int(score*10)}_{int(pct)}"><rect x="0" y="0" width="{pct:.1f}" height="{h}"/></clipPath>'
        f'<g clip-path="url(#c{int(score*10)}_{int(pct)})">{gold}</g></svg>'
    )


for c in RATED:
    r = RATINGS.get(c["slug"])
    if not r:
        c["rating"] = None
        continue
    overall = round(sum(r[f] * RATING_WEIGHTS[f] for f in RATING_WEIGHTS), 1)
    c["rating"] = {
        "overall": overall,
        "word": _rating_word(overall),
        "stars": _stars(overall),
        "factors": [{"key": f, "label": RATING_LABELS[f], "score": r[f],
                     "pct": round(r[f] / 5 * 100)} for f in RATING_WEIGHTS],
    }

# Full-tier CUs ranked by overall rating (drives the best-of ordering).
FULL_RANKED = sorted(
    FULL, key=lambda c: -(c["rating"]["overall"] if c.get("rating") else 0))


def _members_num(v):
    """Accept int or string member count -> int (for sorting)."""
    if isinstance(v, (int, float)):
        return int(v)
    t = str(v).lower().replace("+", "").replace(",", "").strip()
    mult = 1
    if "million" in t:
        mult, t = 1_000_000, t.replace("million", "").strip()
    try:
        return int(float(t) * mult)
    except ValueError:
        return 0


def _members_fmt(n):
    """14000000 -> '14 million+'; 2900000 -> '2.9 million+'; 500000 -> '500,000+'."""
    if n >= 1_000_000:
        m = n / 1_000_000
        return (f"{m:.0f} million+" if abs(m - round(m)) < 0.05 else f"{m:.1f} million+")
    return f"{n:,}+"


for c in CUS:
    c["members_num"] = _members_num(c["members_approx"])
    c["members_fmt"] = _members_fmt(c["members_num"])

# NCUA call-report list of further credit unions per state (see ncua_states.py).
_SC_PATH = ROOT / "data" / "state_cus.json"
STATE_CUS = json.loads(_SC_PATH.read_text()) if _SC_PATH.exists() else {"states": {}, "totals": {}}


def _money_fmt(n):
    """Total assets in dollars -> '$1.2 billion' / '$845 million'."""
    if n >= 1_000_000_000:
        return f"${n / 1_000_000_000:.1f} billion"
    return f"${n / 1_000_000:,.0f} million"


def _quarter_label(q):
    try:
        y, m = q.split("-")
        return f"{ {'03': 'March 31', '06': 'June 30', '09': 'September 30', '12': 'December 31'}[m]}, {y}"
    except (ValueError, KeyError):
        return q


for _lst in STATE_CUS["states"].values():
    for _c in _lst:
        _c["members_fmt"] = f"{_c['members']:,}"
        _c["assets_fmt"] = _money_fmt(_c["assets"])
        _c["site_label"] = (_c.get("website") or "").replace("https://", "").replace("www.", "")
STATE_CUS_ASOF = _quarter_label(STATE_CUS.get("quarter", ""))

# Directory order: A–Z by name.
DIRECTORY = sorted(CUS, key=lambda c: c["name"].lower())

PAGES = []  # (url_path, priority) for sitemap


def org_schema():
    return {
        "@type": "Organization",
        "name": "Credit Union Reviewer",
        "url": BASE_URL,
    }


def breadcrumb_schema(crumbs):
    return {
        "@context": "https://schema.org",
        "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": i + 1, "name": c["name"],
             "item": BASE_URL + "/" + c["href"].replace("index.html", "")}
            for i, c in enumerate(crumbs)
        ],
    }


def article_schema(title, desc, url, rating=None, item_name=None):
    s = {
        "@context": "https://schema.org",
        "@type": "Review" if rating else "Article",
        "headline": title,
        "description": desc,
        "url": url,
        "dateModified": VERIFIED_DATE,
        "author": {"@type": "Person", "name": "Nathan Blake"},
        "publisher": org_schema(),
    }
    if rating:
        s["itemReviewed"] = {"@type": "BankOrCreditUnion", "name": item_name}
        s["reviewRating"] = {"@type": "Rating", "ratingValue": rating,
                             "bestRating": 5, "worstRating": 1}
    return s


def faq_schema(faqs):
    return {
        "@context": "https://schema.org",
        "@type": "FAQPage",
        "mainEntity": [
            {"@type": "Question", "name": f["q"],
             "acceptedAnswer": {"@type": "Answer", "text": f["a"]}}
            for f in faqs
        ],
    }


def render(template, out_path, *, title, meta_description, depth, schemas=None,
           breadcrumbs=None, og_type="website", **ctx):
    url = BASE_URL + "/" + (out_path.replace("index.html", "") if out_path != "index.html" else "")
    rel = "../" * depth
    schema_json = json.dumps(schemas if len(schemas or []) != 1 else schemas[0], ensure_ascii=False) if schemas else json.dumps(org_schema())
    html = env.get_template(template).render(
        title=title, meta_description=meta_description, canonical=url,
        rel=rel, last_verified=VERIFIED_DATE, schema_json=schema_json,
        build_version=BUILD_VERSION, update_frequency=UPDATE_FREQUENCY,
        rates_as_of=RATES_AS_OF, calc_default_apr=f"{CALC_DEFAULT_APR:.2f}",
        mtg_default_apr=f"{MTG_DEFAULT_APR:.2f}",
        breadcrumbs=breadcrumbs, og_type=og_type, **TOKENS, **CTAS, **ctx,
    )
    out = DIST / out_path
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html)
    PAGES.append(out_path.replace("index.html", ""))


def main():
    if DIST.exists():
        shutil.rmtree(DIST)
    DIST.mkdir()
    shutil.copytree(ROOT / "static", DIST / "static")

    by_slug = {c["slug"]: c for c in CUS}

    # Prepare comparison matchups up front so review pages can link them.
    matchups = [m for m in MATCHUPS if not m.get("skip")]
    seen, uniq = set(), []
    for m in matchups:
        key = frozenset((m["a"], m["b"]))
        if key in seen:
            continue
        seen.add(key)
        m["slug"] = f"{m['a']}-vs-{m['b']}"
        m["a_name"], m["b_name"] = by_slug[m["a"]]["name"], by_slug[m["b"]]["name"]
        uniq.append(m)
    matchups = uniq
    cu_to_matchups = {}
    for m in matchups:
        cu_to_matchups.setdefault(m["a"], []).append({"slug": m["slug"], "other": by_slug[m["b"]]["name"]})
        cu_to_matchups.setdefault(m["b"], []).append({"slug": m["slug"], "other": by_slug[m["a"]]["name"]})


    # ---------- Homepage ----------
    home_schema = {
        "@context": "https://schema.org",
        "@type": "WebSite",
        "name": "Credit Union Reviewer",
        "url": BASE_URL,
        "publisher": org_schema(),
    }
    render(
        "home.html", "index.html",
        title=f"Credit Union Reviewer — Honest Reviews of {len(CUS)} US Credit Unions ({YEAR})",
        meta_description=f"Plain-English reviews of {len(CUS)} US credit unions: who can actually join, real pros and cons, and the credit unions anyone in America can join. Updated 2026.",
        depth=0, schemas=[home_schema],
        cu_count=len(CUS), acj_count=len(ACJ),
        acj_featured=[c for c in ACJ if c["slug"] in ("penfed", "alliant", "consumers", "blue-fcu")],
        top_picks=FULL_RANKED[:8],
    )

    # ---------- Best credit unions ----------
    best_faqs = [
        {"q": "What is the #1 credit union in America?",
         "a": "By size, Navy Federal Credit Union is by far the largest US credit union, with over 15 million members. 'Best' depends on what you need: PenFed and Alliant lead for nationwide accessibility, while regional standouts like SECU North Carolina or BECU may be stronger if you qualify."},
        {"q": "Are credit unions safer than banks?",
         "a": "They're equally safe. Federally insured credit unions are covered by the NCUA up to $250,000 per share owner, per institution, per ownership category — the same protection FDIC insurance gives bank deposits, backed by the US government."},
        {"q": "Can I join a credit union if I don't qualify through work or location?",
         "a": "Usually yes. Many credit unions — including PenFed, Alliant, and over a dozen others we review — let anyone join through a one-time charity donation of $5–$25 or a free association membership."},
        {"q": "Do credit unions really have better rates than banks?",
         "a": "On average, yes. Credit unions consistently beat bank averages on savings, CDs, auto loans, and credit card rates because they return profits to members. The best online banks are competitive on savings rates, though, so it pays to compare both."},
    ]
    url = BASE_URL + "/best-credit-unions/"
    render(
        "best.html", "best-credit-unions/index.html",
        title=f"The 26 Best Credit Unions of {YEAR}, Ranked | Credit Union Reviewer",
        meta_description="We ranked America's best credit unions on rates, fees, accessibility, and digital banking. Includes which ones anyone in the US can join. Verified 2026.",
        depth=1, og_type="article",
        schemas=[article_schema(f"The Best Credit Unions of {YEAR}",
                                "America's best credit unions, ranked and reviewed.", url),
                 faq_schema(best_faqs),
                 breadcrumb_schema([{"name": "Home", "href": ""},
                                    {"name": "Best Credit Unions", "href": "best-credit-unions/"}])],
        breadcrumbs=[{"name": "Home", "href": "index.html"},
                     {"name": "Best Credit Unions", "href": "best-credit-unions/index.html"}],
        ranked=FULL_RANKED, acj_count=len(ACJ), faqs=best_faqs,
    )

    # ---------- Anyone can join ----------
    acj_faqs = [
        {"q": "Is joining a credit union through a charity donation legitimate?",
         "a": "Completely. Federal credit union rules allow membership through affiliated associations, and the donations fund real nonprofits. The credit union usually processes the donation during account opening — it's a standard, regulator-approved practice."},
        {"q": "What's the cheapest credit union anyone can join?",
         "a": "Several, including PenFed, require no donation at all — just open a share account with a small deposit. Where a donation is required it is usually small: Blue Federal Credit Union, for example, asks for a $10 opening deposit, of which $5 establishes membership and $5 supports the Blue Foundation."},
        {"q": "Do I have to keep donating to stay a member?",
         "a": "No. The donation is one-time. Once you're a member, you stay a member as long as you keep your share account open (usually a $5 minimum balance), even if you move or change jobs."},
        {"q": "Will joining multiple credit unions hurt my credit?",
         "a": "Opening deposit accounts generally doesn't affect your credit score. Some credit unions run a soft credit check or ChexSystems review at account opening, which doesn't impact your score. Applying for loans or credit cards is a different story — those involve hard inquiries."},
    ]
    url = BASE_URL + "/anyone-can-join/"
    render(
        "anyone.html", "anyone-can-join/index.html",
        title=f"{len(ACJ)} Credit Unions Anyone Can Join in {YEAR} (Verified List)",
        meta_description="The verified list of credit unions anyone in the US can join — open membership through small one-time donations of $5–$25. No employer or location requirements.",
        depth=1, og_type="article",
        schemas=[article_schema("Credit Unions Anyone Can Join",
                                "Verified open-membership credit unions in the US.", url),
                 faq_schema(acj_faqs),
                 breadcrumb_schema([{"name": "Home", "href": ""},
                                    {"name": "Anyone Can Join", "href": "anyone-can-join/"}])],
        breadcrumbs=[{"name": "Home", "href": "index.html"},
                     {"name": "Anyone Can Join", "href": "anyone-can-join/index.html"}],
        acj=ACJ, faqs=acj_faqs,
    )

    # ---------- CU vs bank ----------
    vs_faqs = [
        {"q": "Is my money safer in a bank or a credit union?",
         "a": "Equally safe. NCUA insurance (credit unions) and FDIC insurance (banks) both protect up to $250,000 per person, per institution, per ownership category, and both are backed by the US government."},
        {"q": "Why are credit union rates better?",
         "a": "Credit unions are not-for-profit cooperatives owned by their members. Money that a bank would pay to shareholders gets returned to members as higher deposit rates, lower loan rates, and lower fees."},
        {"q": "What are the downsides of credit unions?",
         "a": "The honest ones: membership eligibility requirements (though often easy to meet), technology that can lag the biggest banks, and smaller branch networks — partially offset by shared branching, which gives members access to thousands of cooperating branches nationwide."},
        {"q": "Can a business use a credit union?",
         "a": "Many credit unions offer business checking, lending, and merchant services — often with lower fees than banks. Larger commercial needs may still be better served by a bank with a bigger treasury-management operation."},
    ]
    url = BASE_URL + "/credit-union-vs-bank/"
    render(
        "vsbank.html", "credit-union-vs-bank/index.html",
        title=f"Credit Union vs Bank: An Honest {YEAR} Comparison",
        meta_description="Credit unions beat banks on rates and fees; banks win on tech and convenience. An honest side-by-side comparison, including when a bank is the better choice.",
        depth=1, og_type="article",
        schemas=[article_schema("Credit Union vs Bank", "An honest comparison.", url),
                 faq_schema(vs_faqs),
                 breadcrumb_schema([{"name": "Home", "href": ""},
                                    {"name": "Credit Union vs Bank", "href": "credit-union-vs-bank/"}])],
        breadcrumbs=[{"name": "Home", "href": "index.html"},
                     {"name": "Credit Union vs Bank", "href": "credit-union-vs-bank/index.html"}],
        acj_count=len(ACJ), faqs=vs_faqs,
    )

    # ---------- How to join ----------
    join_faqs = [
        {"q": "How much does it cost to join a credit union?",
         "a": "Typically $5–$25: a small share deposit (usually $5) that establishes your ownership stake, plus, at some credit unions, a one-time association donation. The share deposit stays in your savings account and is yours."},
        {"q": "Can I belong to more than one credit union?",
         "a": "Yes, and many people do — for example, one local credit union for branch access and one open-membership credit union for its rates. There's no limit."},
        {"q": "Do I lose membership if I change jobs or move?",
         "a": "Almost never. Most credit unions follow 'once a member, always a member' — as long as you keep your share account open, you remain a member for life."},
        {"q": "Can family members join through me?",
         "a": "At most credit unions, yes. Immediate family — and at some, anyone in your household — becomes eligible once you're a member. Eligibility often extends across generations."},
    ]
    url = BASE_URL + "/how-to-join/"
    render(
        "howtojoin.html", "how-to-join/index.html",
        title=f"How to Join a Credit Union: Field of Membership Explained ({YEAR})",
        meta_description="Field of membership, explained in plain English: employer, community, and association eligibility — plus the donation loophole that lets anyone join a credit union.",
        depth=1, og_type="article",
        schemas=[article_schema("How to Join a Credit Union",
                                "Field of membership explained.", url),
                 faq_schema(join_faqs),
                 breadcrumb_schema([{"name": "Home", "href": ""},
                                    {"name": "How to Join", "href": "how-to-join/"}])],
        breadcrumbs=[{"name": "Home", "href": "index.html"},
                     {"name": "How to Join", "href": "how-to-join/index.html"}],
        acj_count=len(ACJ), faqs=join_faqs,
    )

    # ---------- NCUA ----------
    ncua_faqs = [
        {"q": "Is NCUA insurance as good as FDIC insurance?",
         "a": "Yes — identical dollar coverage ($250,000 per share owner, per insured credit union, per ownership category) and the same backing: the full faith and credit of the US government. No member has ever lost a penny of NCUA-insured funds."},
        {"q": "How do I check if my credit union is NCUA insured?",
         "a": "Use the NCUA's Credit Union Locator at ncua.gov, or look for the official NCUA insurance sign on the credit union's website and branches. Every credit union reviewed on this site is federally insured."},
        {"q": "Are all credit unions federally insured?",
         "a": "Nearly all, but not every single one. A small number of state-chartered credit unions carry private insurance instead of NCUA coverage. Private insurance is not backed by the federal government, so it's worth verifying before opening an account."},
        {"q": "Can I insure more than $250,000 at one credit union?",
         "a": "Yes, through ownership categories. Individual accounts, joint accounts, and certain retirement accounts are insured separately, so a couple using individual plus joint accounts can have $1 million or more fully insured at a single institution."},
    ]
    url = BASE_URL + "/ncua-insurance/"
    render(
        "ncua.html", "ncua-insurance/index.html",
        title="NCUA Insurance Explained: Is Your Money Safe in a Credit Union?",
        meta_description="NCUA vs FDIC insurance compared: both protect $250,000 per person, backed by the US government. How credit union deposit insurance works, in plain English.",
        depth=1, og_type="article",
        schemas=[article_schema("NCUA Insurance Explained",
                                "NCUA vs FDIC, compared in plain English.", url),
                 faq_schema(ncua_faqs),
                 breadcrumb_schema([{"name": "Home", "href": ""},
                                    {"name": "NCUA Insurance", "href": "ncua-insurance/"}])],
        breadcrumbs=[{"name": "Home", "href": "index.html"},
                     {"name": "NCUA Insurance", "href": "ncua-insurance/index.html"}],
        faqs=ncua_faqs,
    )

    # ---------- Reviews (100) ----------
    for cu in CUS:
        path = f"reviews/{cu['slug']}/index.html"
        url = f"{BASE_URL}/reviews/{cu['slug']}/"
        kind = "Review" if cu["tier"] == "full" else "Review & Profile"
        desc = (f"{cu['name']} review: who can join, rates and products, pros and cons, "
                f"and NCUA insurance details. {cu['fom'].get('easy_path') or ''}").strip()[:158]
        render(
            "review.html", path,
            title=f"{cu['name']} {kind} ({YEAR}): Membership, Rates, Pros & Cons",
            meta_description=desc, depth=2, og_type="article",
            schemas=[article_schema(f"{cu['name']} Review", desc, url,
                                    rating=(cu["rating"]["overall"] if cu.get("rating") else None),
                                    item_name=cu["name"]),
                     breadcrumb_schema([{"name": "Home", "href": ""},
                                        {"name": "Reviews", "href": "best-credit-unions/"},
                                        {"name": cu["name"], "href": f"reviews/{cu['slug']}/"}])],
            breadcrumbs=[{"name": "Home", "href": "index.html"},
                         {"name": "Best Credit Unions", "href": "best-credit-unions/index.html"},
                         {"name": cu["name"], "href": f"reviews/{cu['slug']}/index.html"}],
            cu=cu, state_name=STATE_NAMES[cu["hq_state"]],
            comparisons=cu_to_matchups.get(cu["slug"], []),
            visit_url=LINKS.get(cu["slug"], cu["website"]), outbound_rel=OUTBOUND_REL,
        )

    # ---------- State pages (50 + index) ----------
    acj_top = [c for c in ACJ if c["slug"] in
               ("penfed", "alliant", "consumers", "blue-fcu", "american-heritage", "dcu")]
    by_state = {}
    for cu in CUS:
        by_state.setdefault(cu["hq_state"], []).append(cu)
    for cus in by_state.values():
        cus.sort(key=lambda c: (c["tier"] != "full", -c.get("assets_b_approx", 0)))

    states_ctx = [{"abbr": ab, "name": STATE_NAMES[ab], "count": len(by_state.get(ab, [])),
                   "total": STATE_CUS["totals"].get(ab, 0)}
                  for ab in sorted(STATE_NAMES, key=lambda a: STATE_NAMES[a])]
    render(
        "state_index.html", "state/index.html",
        title="Best Credit Unions by State (All 50 States) | Credit Union Reviewer",
        meta_description="Find the best credit unions in your state — local standouts plus the open-membership credit unions available everywhere. All 50 states covered.",
        depth=1,
        schemas=[breadcrumb_schema([{"name": "Home", "href": ""},
                                    {"name": "By State", "href": "state/"}])],
        breadcrumbs=[{"name": "Home", "href": "index.html"},
                     {"name": "By State", "href": "state/index.html"}],
        states=states_ctx,
    )

    for ab, name in STATE_NAMES.items():
        local = by_state.get(ab, [])
        more = STATE_CUS["states"].get(ab, [])
        path = f"state/{ab.lower()}/index.html"
        url = f"{BASE_URL}/state/{ab.lower()}/"
        desc = (f"The best credit unions in {name} for {YEAR}: "
                + (f"{local[0]['name']} leads our picks. " if local else "")
                + (f"Plus {len(more)} more of the largest local credit unions" if more else "Plus credit unions")
                + " and open-membership options.")
        if len(desc) > 158:
            desc = (f"Best credit unions in {name} ({YEAR}): our reviewed picks, "
                    f"{len(more)} more of the largest local credit unions, and open-membership options.")[:158]
        render(
            "state.html", path,
            title=f"Best Credit Unions in {name} ({YEAR}) | Credit Union Reviewer",
            meta_description=desc, depth=2, og_type="article",
            schemas=[article_schema(f"Best Credit Unions in {name}", desc, url),
                     breadcrumb_schema([{"name": "Home", "href": ""},
                                        {"name": "By State", "href": "state/"},
                                        {"name": name, "href": f"state/{ab.lower()}/"}])],
            breadcrumbs=[{"name": "Home", "href": "index.html"},
                         {"name": "By State", "href": "state/index.html"},
                         {"name": name, "href": f"state/{ab.lower()}/index.html"}],
            state_name=name, local_cus=local, acj_top=acj_top,
            more_cus=more, ncua_total=STATE_CUS["totals"].get(ab, 0), ncua_asof=STATE_CUS_ASOF,
        )

    # ---------- Simple pages ----------
    # ---------- Data-driven table for the rewards-checking guide ----------
    _rc = sorted((c for c in RATED if c.get("status") != "closed"
                  and c["rates"].get("checking_apy") is not None
                  and c["rates"]["checking_apy"] >= 1.0
                  and "checking_apy" not in (c["rates"].get("unverified_fields") or [])),
                 key=lambda c: -c["rates"]["checking_apy"])
    _rc_rows = "".join(
        f'<tr><td><a href="../reviews/{_c["slug"]}/index.html">{_c["name"]}</a></td>'
        f'<td>{_c["rates"]["checking_apy"]:.2f}%</td><td>{_c["rates"].get("checking_note") or ""}</td>'
        f'<td>{"Yes" if _c["fom"].get("anyone_can_join") else "No"}</td></tr>' for _c in _rc)
    RC_TABLE = ('<div class="table-wrap"><table><thead><tr><th>Credit union</th><th>Checking APY (qualified)</th>'
                '<th>What it takes</th><th>Anyone can join?</th></tr></thead><tbody>' + _rc_rows + "</tbody></table></div>")
    _rc_count = len(_rc)
    _rc_low = sum(1 for c in RATED if c.get("status") != "closed" and c["rates"].get("checking_apy") is not None
                  and c["rates"]["checking_apy"] <= 0.10)
    _rc_zero = sum(1 for c in RATED if c.get("status") != "closed" and c["rates"].get("checking_apy") is not None
                   and c["rates"]["checking_apy"] == 0)

    # ---------- Data-driven table for the cost-to-join guide ----------
    _join_rows = "".join(
        f'<tr><td><a href="../reviews/{_c["slug"]}/index.html">{_c["name"]}</a></td>'
        f'<td>{_c["hq_state"]}</td><td>{_c["fom"].get("join_cost") or "not stated"}</td></tr>'
        for _c in sorted((c for c in ACJ if c.get("status") not in ("merged", "closed")), key=lambda c: c["name"]))
    JOIN_TABLE = ('<div class="table-wrap"><table><thead><tr><th>Credit union</th><th>HQ</th>'
                  '<th>Up-front cost to join</th></tr></thead><tbody>' + _join_rows + "</tbody></table></div>")
    _join_count = sum(1 for c in ACJ if c.get("status") not in ("merged", "closed"))

    # ---------- Data-driven table for the standard-vs-promo certificates guide ----------
    _promo_rows = []
    for _c in sorted((c for c in RATED if c["rates"].get("cd_special")), key=lambda c: c["name"]):
        _r = _c["rates"]; _sp = _r["cd_special"]
        _std = f'{_r["cd_12"]:.2f}%' + (" (unconfirmed)" if "cd_12" in (_r.get("unverified_fields") or []) else "")
        _promo_rows.append(
            f'<tr><td><a href="../reviews/{_c["slug"]}/index.html">{_c["name"]}</a></td>'
            f'<td>{_std}</td><td><strong>{_sp["apy"]:.2f}%</strong> ({_sp["term"]})</td>'
            f'<td>{_sp.get("min_deposit") or "n/a"}</td><td>{_sp.get("condition") or ""}</td></tr>')
    _low_std = sorted((c for c in RATED if c["rates"]["cd_12"] < 2.5
                       and "cd_12" not in (c["rates"].get("unverified_fields") or [])),
                      key=lambda c: c["rates"]["cd_12"])
    _low_list = ", ".join(f'{c["name"]} ({c["rates"]["cd_12"]:.2f}%)' for c in _low_std) or "none this month"
    PROMO_TABLE = ('<div class="table-wrap"><table><thead><tr><th>Credit union</th><th>Standard 12-month</th>'
                   '<th>Best special</th><th>Minimum</th><th>Main condition</th></tr></thead><tbody>'
                   + "".join(_promo_rows) + "</tbody></table></div>")

    # ---------- Data-driven table for the auto-loan-rates guide ----------
    # AUTO_TERMS: the conditions attached to each credit union's advertised new-auto floor,
    # read on its own site at the publish check (AUTO_CHECKED). Only credit unions listed here
    # appear in the guide; the rate itself always comes from rates.json. Remove a credit union
    # (or update its note) when an audit finds the conditions changed or the rate can't be re-read.
    AUTO_CHECKED = "2026-12-08"
    AUTO_TERMS = {
        "navy-federal": "12-36 months; model year 2025 or newer with under 7,500 miles",
        "secu-north-carolina": "36 months; lends to residents of NC, SC, GA, TN and VA",
        "schoolsfirst": "36-60 months; includes a 0.75% discount for automatic payment from a SchoolsFirst account",
        "becu": "2024 and newer; 60 months or less; up to 90% loan-to-value",
        "golden-1": "No term or model year given on its rates page",
        "america-first": "Utah rate, 5-year term; one auto rate for new and used",
        "rbfcu": "Promotional rate through Dec. 31, 2026; up to 60 months",
        "suncoast": "Model year 2025 and newer; rates vary by term",
        "first-tech": "2025 and newer; up to 65 months",
        "dcu": "New or used; up to 65 months; includes a 0.50% discount for $500+ monthly direct deposit and electronic payment",
        "sdccu": "Model years 2025-2027; up to 66 months",
        "bethpage": "60 months; up to 90% loan-to-value",
        "lake-michigan": "New or used, 2019 and newer; up to 66 months; includes a 0.25% Auto Pay discount",
        "idaho-central": "48 months",
        "delta-community": "Up to 60 months",
        "wright-patt": "2023 or newer; up to 63 months",
        "patelco": "2025 and newer; up to 48 months (another Patelco page says auto rates start at 5.29%)",
        "redstone": "2024 or newer with under 10,000 miles; up to 60 months",
        "connexus": "2025 and newer; 24-month term; includes 2% in discounts for digital banking with eStatements and automatic payment",
        "consumers": "2025 and newer; up to 60 months; includes a 0.50% discount for using its Car Buying Service (4.99% without)",
    }
    _au = sorted((c for c in RATED if c.get("status") != "closed"
                  and c["slug"] in AUTO_TERMS
                  and c["rates"].get("auto_new_apr") is not None
                  and "auto_new_apr" not in (c["rates"].get("unverified_fields") or [])),
                 key=lambda c: c["rates"]["auto_new_apr"])
    _au_left_out = sorted(c["name"] for c in RATED if c.get("status") != "closed" and c not in _au)
    def _pmt(apr, n=60, amt=30000):
        r = apr / 100 / 12
        return amt * r / (1 - (1 + r) ** -n)
    _au_rows = "".join(
        f'<tr><td><a href="../reviews/{_c["slug"]}/index.html">{_c["name"]}</a></td>'
        f'<td>{_c["rates"]["auto_new_apr"]:.2f}%</td>'
        f'<td>{AUTO_TERMS[_c["slug"]]}</td>'
        f'<td>${_pmt(_c["rates"]["auto_new_apr"]):,.0f}</td>'
        f'<td>{"Yes" if _c["fom"].get("anyone_can_join") else "No"}</td></tr>' for _c in _au)
    AUTO_TABLE = ('<div class="table-wrap"><table><thead><tr><th>Credit union</th><th>New-auto APR (as low as)</th>'
                  '<th>What the lowest rate requires</th>'
                  '<th>Monthly payment on $30,000 over 60 months at that APR</th><th>Anyone can join?</th></tr></thead><tbody>'
                  + _au_rows + "</tbody></table></div>")
    _au_lo, _au_hi = (_au[0], _au[-1]) if _au else (None, None)
    _au_gap = (_pmt(_au_hi["rates"]["auto_new_apr"]) - _pmt(_au_lo["rates"]["auto_new_apr"])) * 60 if _au else 0
    _au_count = len(_au)
    _au_left_txt = (", ".join(_au_left_out[:-1]) + " and " + _au_left_out[-1]) if len(_au_left_out) > 1 else "".join(_au_left_out)

    # ---------- Data-driven table for the mortgage-points guide ----------
    # MORTGAGE_TERMS: the points or fees attached to the 30-year fixed APR we record for each
    # credit union, read on its own site at MORTGAGE_CHECKED. Only credit unions listed here
    # appear; the APR always comes from rates.json and drops out if flagged unverified.
    MORTGAGE_CHECKED = "between December 23 and December 31, 2026"
    MORTGAGE_TERMS = {
        "navy-federal": ("0.750 points", "Conventional 30-year row; its footnote says the quote includes a 1.00% loan origination fee, which may be waived for a 0.25% higher rate"),
        "golden-1": ("0 points", "30-year fixed conforming purchase row; rates as of Dec. 31, 2026"),
        "america-first": ("0.375 points", "Lowest-points 30-year row; no zero-point 30-year row is published (rates effective Dec. 30, 2026)"),
        "becu": ("0.125 points", "The only 30-year fixed conforming row on its rate sheet effective Dec. 30, 2026; BECU says its fixed-rate mortgages carry no origination fee"),
        "dcu": ("-0.125 points (a credit)", "Purchase row; the 0-point refinance row has the same APR (read Dec. 31, 2026)"),
        "rbfcu": ("0 points", "Conventional 30-year row; 0% origination fee"),
        "consumers": ("0 points", "No origination fee shown"),
        "first-tech": ("-0.125 points (a credit)", "30-year fixed purchase row, the only conforming 30-year row it publishes; rates effective Dec. 30, 2026"),
    }
    _mg = sorted((c for c in RATED if c.get("status") != "closed"
                  and c["slug"] in MORTGAGE_TERMS
                  and c["rates"].get("mortgage_30_apr") is not None
                  and "mortgage_30_apr" not in (c["rates"].get("unverified_fields") or [])),
                 key=lambda c: c["rates"]["mortgage_30_apr"])
    _mg_rows = "".join(
        f'<tr><td><a href="../reviews/{_c["slug"]}/index.html">{_c["name"]}</a></td>'
        f'<td>{_c["rates"]["mortgage_30_apr"]:.3f}%</td>'
        f'<td>{MORTGAGE_TERMS[_c["slug"]][0]}</td>'
        f'<td>{MORTGAGE_TERMS[_c["slug"]][1]}</td></tr>' for _c in _mg)
    MORTGAGE_TABLE = ('<div class="table-wrap"><table><thead><tr><th>Credit union</th><th>30-year fixed APR we record</th>'
                      '<th>Points or fee in that quote</th><th>Note</th></tr></thead><tbody>'
                      + _mg_rows + "</tbody></table></div>")
    _mg_count = len(_mg)
    _mg_pts = sum(1 for _c in _mg if not MORTGAGE_TERMS[_c["slug"]][0].startswith("0 points"))
    _mg_open = [_c["name"].split(", now part of")[0] for _c in _mg if (_c.get("fom") or {}).get("anyone_can_join")]
    _mg_open_txt = (", ".join(_mg_open[:-1]) + " and " + _mg_open[-1]) if len(_mg_open) > 1 else "".join(_mg_open)
    _mg_open_sent = (f"Of the credit unions in the table, {_mg_open_txt} {'has' if len(_mg_open) == 1 else 'have'} a membership path anyone in the US can use. See "
                     if _mg_open else "See ")

    # ---------- Data-driven table for the new-money certificates guide ----------
    # Every row comes from rates.json: a cd_special whose condition (read on the credit union's
    # own site) says new money is required, re-confirmed within NM_MAX_AGE_DAYS of the rates as-of date.
    NM_MAX_AGE_DAYS = 14
    _nm_asof = date.fromisoformat(RATES_AS_OF)
    _nm = sorted((c for c in RATED if c.get("status") != "closed"
                  and (c["rates"].get("cd_special") or {}).get("apy") is not None
                  and "new money" in (c["rates"]["cd_special"].get("condition") or "").lower()
                  and (_nm_asof - date.fromisoformat(c["rates"]["cd_special"].get("as_of") or "2000-01-01")).days <= NM_MAX_AGE_DAYS),
                 key=lambda c: -c["rates"]["cd_special"]["apy"])
    def _nm_std(c):
        v = c["rates"].get("cd_12")
        if v is None or "cd_12" in (c["rates"].get("unverified_fields") or []):
            return "Not confirmed"
        return f"{v:.2f}%"
    _nm_rows = "".join(
        f'<tr><td><a href="../reviews/{_c["slug"]}/index.html">{_c["name"]}</a></td>'
        f'<td>{_c["rates"]["cd_special"]["apy"]:.2f}%</td>'
        f'<td>{_c["rates"]["cd_special"]["term"]}</td>'
        f'<td>{_c["rates"]["cd_special"].get("min_deposit") or "Not stated"}</td>'
        f'<td>{_c["rates"]["cd_special"]["condition"]}</td>'
        f'<td>{_nm_std(_c)}</td></tr>' for _c in _nm)
    NM_TABLE = ('<div class="table-wrap"><table><thead><tr><th>Credit union</th><th>Special APY</th><th>Term</th>'
                '<th>Minimum</th><th>What the credit union says</th><th>Its standard 12-month APY</th></tr></thead><tbody>'
                + _nm_rows + "</tbody></table></div>")
    _nm_count = len(_nm)
    _nm_specials_total = sum(1 for c in RATED if c.get("status") != "closed" and (c["rates"].get("cd_special") or {}).get("apy") is not None
                             and (_nm_asof - date.fromisoformat(c["rates"]["cd_special"].get("as_of") or "2000-01-01")).days <= NM_MAX_AGE_DAYS)

    simple_pages = {
        "cost-to-join-credit-union": ("What It Costs to Join a Credit Union: Share Deposits, Fees and Donations", True, f"""<p class="lede">Joining a credit union usually costs a few dollars, not a few hundred. But the up-front amount is made of different pieces depending on the credit union: a share deposit you keep, a one-time membership fee you don't, or a small donation to a partner charity or association that makes you eligible in the first place.</p>
<h2>The three pieces of a join cost</h2>
<ul>
<li><strong>Share deposit.</strong> Every credit union member owns at least one share, usually by keeping a small minimum in a savings account. It is your money: it stays in your account, and you get it back if you close the account.</li>
<li><strong>Membership fee.</strong> Some credit unions also charge a one-time, non-refundable fee to open your membership. Where we found one, it is small.</li>
<li><strong>Eligibility donation or association dues.</strong> Credit unions with an anyone-can-join path often ask you to join a partner association or give to a partner foundation. That one-time payment is what puts you inside the field of membership. Several credit unions pay it for you.</li>
</ul>
<h2>What the anyone-can-join credit unions charge</h2>
<p>These are the {_join_count} credit unions on this site that anyone in the US can join, with the up-front cost each one lists on its own website, as recorded on our review pages (data last verified {VERIFIED_DATE}). We re-check join costs every week, but a few sites block automated checks, so treat the table as a starting point:</p>
{JOIN_TABLE}
<p class="note">Join costs and partner organizations change. Confirm the amount on the credit union's membership page when you apply, and check whether a donation is only needed if you don't already qualify another way.</p>
<h2>How to keep the cost down</h2>
<ul>
<li><strong>Check whether you already qualify.</strong> If you live, work, worship or study in a credit union's area, or a family member is a member, you may not need the donation or association route at all. Our <a href="../can-i-join/index.html">Can I Join? finder</a> helps.</li>
<li><strong>Look for credit unions that cover the fee.</strong> Some credit unions pay the association dues or foundation gift on your behalf. The table above shows where we found that.</li>
<li><strong>Separate the refundable from the non-refundable.</strong> A $25 share deposit is still your money; a $10 fee is not. Compare the part you actually spend.</li>
</ul>
<h2>Is your share deposit insured?</h2>
<p>Yes, at a federally insured credit union. Share accounts are covered by the NCUA's National Credit Union Share Insurance Fund up to $250,000 per share owner, per insured credit union, per ownership category. Fees and donations are payments, not deposits, so they are not insured. See our <a href="../ncua-insurance/index.html">NCUA insurance guide</a>.</p>
<h2>The bottom line</h2>
<p>Wherever the table above gives the full amount, the up-front cost is under $50, and much of it is a deposit you keep. A few credit unions don't state every piece (some leave out the share deposit or the membership cost), so check their join pages before you apply. Read the join page for which piece is a fee, which is a donation, and which is your own money. For the full list of open-membership options, see <a href="../anyone-can-join/index.html">credit unions anyone can join</a>.</p>"""),
        "new-money-certificates": ("New-Money Certificate Specials: What 'New Money' Means and How to Qualify", True, f"""<p class="lede">Some of the best certificate specials at big credit unions come with a catch in the fine print: the deposit has to be <em>new money</em>. Here is what that means, which specials we track carry the rule, and how to make sure your deposit counts.</p>
<h2>What "new money" means</h2>
<p>A new-money special is a promotional certificate rate that only applies to funds the credit union doesn't already hold. Moving savings you already keep at the same credit union into the special usually won't qualify. Credit unions use these offers to attract deposits from other banks, so the definition is about where the money was before you opened the certificate.</p>
<p>Each credit union defines it in its own terms. Some set a look-back window, so money that was on deposit there within a recent period doesn't count. Others simply say the funds must not already be at the credit union, or require only part of the deposit to be new. Read the exact wording on the credit union's own rate page before you move money.</p>
<h2>The new-money specials we track right now</h2>
<p>Of the {_nm_specials_total} certificate specials we track at the credit unions we review in full, {_nm_count} carry a new-money condition on the credit union's own site. Each was re-read on the credit union's website (rates as of {RATES_AS_OF}). The last column shows the same credit union's standard 12-month certificate rate, so you can see what the rule is worth.</p>
{NM_TABLE}
<p class="note">Specials change often and can end without notice. A rate shown here applies to the term and minimum listed; confirm the current rate, the exact new-money rule and any maximum on the credit union's own site before you open a certificate. See all specials and standard rates on our <a href="../rates/index.html">rates page</a>.</p>
<h2>How to make sure your deposit counts</h2>
<ul>
<li><strong>Fund it from another institution.</strong> The simplest way to meet a new-money rule is to move the deposit from a bank or credit union where it sits today, by transfer or check.</li>
<li><strong>Don't pre-stage the money.</strong> If you move funds into your savings account first and open the certificate later, a look-back rule can disqualify them. Open the certificate with the incoming funds, or ask how the credit union handles it.</li>
<li><strong>Check the minimum and how it is opened.</strong> Some specials need a larger opening deposit than standard certificates, and some can only be opened in a branch or by phone.</li>
<li><strong>Know what happens at maturity.</strong> Promotional rates usually last only for the first term. Many certificates renew automatically into a standard certificate, which can pay much less, so put the maturity date in your calendar.</li>
</ul>
<h2>Is the money insured?</h2>
<p>Yes, at a federally insured credit union. Certificates are share accounts covered by the NCUA's National Credit Union Share Insurance Fund up to $250,000 per share owner, per insured credit union, per ownership category. See our <a href="../ncua-insurance/index.html">guide to NCUA insurance</a>.</p>
<h2>The bottom line</h2>
<p>A new-money special can pay well above the same credit union's standard certificate, but only on money that comes from somewhere else. Read the credit union's own definition, fund the certificate directly from another institution, and plan for the rate to drop at maturity. Our guide to <a href="../standard-vs-promo-certificates/index.html">standard vs. promotional certificates</a> explains why the gap exists.</p>"""),
        "credit-union-member-payouts": ("Credit Unions That Pay You Back: Year-End Bonus Dividends, Rebates and Profit Payouts", True, f"""<p class="lede">Some credit unions return part of each year's earnings to members as a lump-sum payment: a bonus dividend, a rebate or a "profit payout". It is one of the clearest ways the cooperative model shows up in your account. Here is how these payouts work, what the credit unions we cover have paid, and what you have to do to qualify.</p>
<h2>What a member payout is</h2>
<p>A credit union is owned by its members, so when it has a good year its board can choose to give money back instead of only building reserves. The payment usually lands once a year, often in January, as a deposit into a savings account. The amount you get depends on how much business you did with the credit union: balances you kept, interest you paid on loans, or the products you use. None of these payouts is guaranteed, and each credit union sets its own rules.</p>
<h2>What five credit unions say about their payouts</h2>
<p>Everything below comes from each credit union's own website, read on December 29, 2026. Amounts are what each credit union has announced; your share depends on your own accounts.</p>
<div class="table-wrap"><table><thead><tr><th>Credit union</th><th>Program</th><th>Latest announced payout</th><th>How your share is figured</th><th>Main conditions</th></tr></thead><tbody>
<tr><td><a href="../reviews/wright-patt/index.html">Wright-Patt Credit Union</a> (Ohio)</td><td>Special Patronage Dividend</td><td>$10 million, to be deposited January 13, 2027; more than $138 million returned since 2008</td><td>Based on how you use products that drive revenue or reduce expenses, including 0.05172% of your annual average share balances and $45 for each first mortgage</td><td>Joined before December 1, 2026 and still a member through January 13, 2027; business account dividends capped at $1,000; "not guaranteed"</td></tr>
<tr><td><a href="../reviews/eastman/index.html">Eastman Credit Union</a> (Tennessee)</td><td>Extraordinary Dividend</td><td>$16 million, paid January 2026; $225 million returned since 1998</td><td>Interest you paid on loans and dividends you earned on deposits during the year</td><td>Approved by the board; "never guaranteed"</td></tr>
<tr><td><a href="../reviews/communityamerica/index.html">CommunityAmerica Credit Union</a> (Kansas City)</td><td>Profit Payout</td><td>$10 million to more than 120,000 members, paid January 14, 2026; $110 million since 2012. Average payout $71, or $264 for members with a mortgage</td><td>Average balances in qualifying products</td><td>A product in at least three of its six categories (for example a $1,000 combined average savings balance for 30 consecutive days, or 7 card transactions a month); approved by the board each year and not guaranteed</td></tr>
<tr><td><a href="../reviews/desert-financial/index.html">Desert Financial Credit Union</a> (Arizona)</td><td>Member Giveback Bonus</td><td>$16 million (its 2026 Member Giveback Bonus), paid by February 1, 2026; $122 million over the past nine years</td><td>Your relationship: average consumer deposit balances, mortgage and qualifying loan balances, and debit card activity</td><td>Rewards or Rewards+ level for six months of the year; primary owner of a Membership Savings account (joint holders don't receive it); no payout under $5; amount not guaranteed</td></tr>
<tr><td><a href="../reviews/dfcu-financial/index.html">DFCU Financial</a> (Michigan)</td><td>Cash Back</td><td>$22.2 million for 2025, the program's 19th consecutive year; $492 million in total</td><td>Estimated at 0.25% of the average monthly balance across eligible checking, savings, loans and IRAs; capped at $10,000 per owner a year</td><td>Average yearly balance of $5,000 at 26 and older ($1,000 at 18&ndash;25, $100 under 18); a member on the deposit date; the board "intends to pay Cash Back every year", but it is not guaranteed</td></tr>
</tbody></table></div>
<p class="note">Only Wright-Patt had announced a payout for 2026 on its own site when we checked. The other amounts are the most recent each credit union has published (mostly paid in early 2026 for 2025). Payouts are decided each year, so the next one can be larger, smaller or skipped.</p>
<h2>How to make sure you qualify</h2>
<ul>
<li><strong>Join in time.</strong> Some programs count only members who joined before a cut-off date and are still members on the payout date. Wright-Patt's 2026 dividend, for example, requires joining before December 1, 2026.</li>
<li><strong>Meet the balance or activity bar.</strong> DFCU sets a minimum average yearly balance by age, CommunityAmerica requires products in three of six categories, and Desert Financial requires its Rewards level for six months.</li>
<li><strong>Check whose name is first.</strong> At Desert Financial only the primary owner receives the bonus; joint holders do not.</li>
<li><strong>Keep the account in good standing.</strong> Some programs leave out members who caused the credit union a loss; DFCU's rules say anyone who does is not eligible.</li>
</ul>
<h2>Should a payout decide where you bank?</h2>
<p>It's a bonus, not a rate. CommunityAmerica's average payout was $71, and DFCU's 0.25% estimate works out to $25 a year for every $10,000 of average balances. Compare the credit union's everyday savings, certificate and loan rates first, and treat the payout as a tie-breaker. A payout also only helps if you can join: each of these credit unions has its own field of membership, listed on its profile.</p>
<h2>The bottom line</h2>
<p>A year-end payout is real money that shows how a member-owned institution differs from a bank, but it's never promised. Read the credit union's own payout page for the current year's rules and dates before you count on it.</p>
"""),
        "credit-union-mortgage-points": ("Why Credit Union Mortgage APRs Don't Line Up: Points and Fees, Explained", True, f"""<p class="lede">Two credit unions can advertise 30-year mortgage APRs a few tenths apart and still be quoting very different deals. The difference is usually points: money you pay at closing to get a lower rate. Here is how points work, and which quotes from the big credit unions we track include them.</p>
<h2>What a point is</h2>
<p>One discount point costs 1% of the loan amount, paid at closing, in exchange for a lower interest rate. On a $400,000 loan, one point is $4,000. Lenders also quote fractions of a point (0.625 points on that loan is $2,500) and sometimes negative points, which are a credit toward your closing costs in exchange for a slightly higher rate. An origination fee works the same way in the math: it is a percentage of the loan you pay up front.</p>
<h2>Why the APR moves with points</h2>
<p>The APR folds the interest rate and certain up-front costs, including points and origination fees, into one yearly figure. So a quote with points shows an APR further above its interest rate, and a quote with a lender credit narrows that gap. That makes the APR a better comparison than the rate alone, but only if you also know what each lender assumed you would pay at closing. Two APRs built on different points are not the same deal.</p>
<h2>What the big credit unions are quoting</h2>
<p>We read the 30-year fixed quote on each credit union's own website and re-checked it {MORTGAGE_CHECKED}. Where a credit union publishes a row with no points and no origination fee, we record that one; where it publishes only rows with points or a fee, we record the row with the fewest. Of the {_mg_count} quotes below, {_mg_pts} include points, a fee or a credit:</p>
{MORTGAGE_TABLE}
<p class="note">Advertised mortgage rates assume a specific loan amount, down payment, credit score and property, and they change daily. Your own quote will differ. Credit unions whose 30-year rate we could not read from their own site (some load rates only in a quote tool or by ZIP code) are left out.</p>
<h2>Should you pay points?</h2>
<p>Paying points makes sense when you will keep the loan long enough for the lower payment to repay what you spent. Divide the cost of the points by how much they cut your monthly payment to get your break-even month. As an illustration only: if $4,000 in points lowered your payment by $80 a month, you would need 50 months to come out ahead. If you expect to sell or refinance before then, a no-point loan is usually the better deal.</p>
<ul>
<li><strong>Ask every lender for the same quote.</strong> Request the rate and APR at zero points, and at one point, for the same loan amount and lock period.</li>
<li><strong>Read the Loan Estimate.</strong> Points and origination charges appear in section A of the Loan Estimate, so you can compare lenders line by line.</li>
<li><strong>Watch for credits.</strong> A quote with negative points lowers your cash at closing but leaves you a higher rate for the life of the loan.</li>
</ul>
<h2>Can you join?</h2>
<p>{_mg_open_sent}<a href="../anyone-can-join/index.html">credit unions anyone can join</a>, our list of the <a href="../best-credit-unions-for-mortgages/index.html">best credit unions for mortgages</a>, and our <a href="../mortgage-calculator/index.html">mortgage calculator</a>.</p>
<h2>The bottom line</h2>
<p>Don't compare mortgage APRs without checking the points behind them. Ask each credit union for a zero-point quote and a quote with points, work out your break-even month, and confirm the current rate on the credit union's own site before you apply.</p>"""),
        "credit-union-auto-loan-rates": ("Credit Union New-Car Loan Rates Right Now: What the Big Names Charge", True, f"""<p class="lede">Credit unions have a reputation for cheap car loans, but the starting rates vary more than most shoppers expect. Here is the lowest new-car APR each of the big credit unions we track advertises on its own website, and what the gap means in dollars.</p>
<h2>New-car loan rates at {_au_count} large credit unions</h2>
<p>We read each rate on the credit union's own website and re-checked it on {AUTO_CHECKED}. Each figure is the lowest "as low as" APR the credit union lists for a new vehicle, with the term and conditions it comes with. The payment column is our arithmetic for a $30,000 loan over 60 months at that APR. It puts the rates on one scale, but the floors are not all for the same term, so treat it as a rough guide.</p>
{AUTO_TABLE}
<p class="note">"As low as" rates go to borrowers with top credit. Several of the floors above already include a discount (automatic payment, direct deposit or a car-buying service), so without it your rate would be higher. A few credit unions print one rate for new and used cars. Your own rate depends on your credit, term and vehicle. We left out {_au_left_txt}, because we could not re-read a current new-auto rate on their own sites for this guide.</p>
<h2>What the spread is worth</h2>
<p>At these advertised floors, the same $30,000, 60-month loan costs about ${_au_gap:,.0f} more in total payments at {_au_hi["name"] if _au_hi else ""} ({_au_hi["rates"]["auto_new_apr"] if _au_hi else 0:.2f}%) than at {_au_lo["name"] if _au_lo else ""} ({_au_lo["rates"]["auto_new_apr"] if _au_lo else 0:.2f}%). Terms and conditions differ, so the real gap for your loan may be smaller or larger, but it is the reason to get two or three quotes before you sign at the dealership.</p>
<h2>How to get a credit union's best auto rate</h2>
<ul>
<li><strong>Get pre-approved before you shop.</strong> A pre-approval tells you your real rate and gives you a number to beat if the dealer offers financing.</li>
<li><strong>Check the term.</strong> The lowest rate is often for a shorter term. A longer loan lowers the payment but usually carries a higher rate and more total interest.</li>
<li><strong>Ask about discounts.</strong> Some credit unions cut the rate for automatic payments from an account there, for direct deposit, or for buying through their car-buying service. Check whether the advertised rate already includes the discount.</li>
<li><strong>Read the fine print on "as low as".</strong> The advertised floor needs strong credit. Ask what rate you actually qualify for.</li>
</ul>
<h2>Can you join?</h2>
<p>Several of these credit unions have a path anyone in the US can use, often through a small association fee or donation. See <a href="../anyone-can-join/index.html">credit unions anyone can join</a>, our guide to <a href="../cost-to-join-credit-union/index.html">what it costs to join</a>, and our <a href="../auto-loan-calculator/index.html">auto loan calculator</a>.</p>
<h2>The bottom line</h2>
<p>A credit union car loan can beat dealer financing, but not all credit unions are equally cheap. Compare the starting rates above, get pre-approved where you can join, and confirm the current rate on the credit union's own site before you apply.</p>"""),
        "credit-union-rewards-checking": ("Credit Union Rewards Checking: Who Pays the Most, and What You Have to Do", True, f"""<p class="lede">Most big credit unions pay next to nothing on checking. A handful run rewards checking accounts that pay several percent, but only on a capped balance and only in months when you meet the requirements. Here is who pays the most among the credit unions we track, and what each one asks of you.</p>
<h2>The rewards checking leaders</h2>
<p>We read the checking rates on each fully reviewed credit union's own website (rates as of {RATES_AS_OF}). These {_rc_count} pay 1.00% APY or more on checking when you qualify:</p>
{RC_TABLE}
<p>By contrast, {_rc_low} of the 26 credit unions we track pay 0.10% APY or less on checking, and {_rc_zero} of those pay nothing at all. That is not a knock on them: many have no monthly fees, which can be worth more to you than the interest.</p>
<h2>How rewards checking works</h2>
<ul>
<li><strong>Monthly requirements.</strong> You usually need a set number of debit card purchases, a direct deposit, e-statements, or some mix of these. Miss one in a month and that month's rate drops to a token amount, or to nothing at some credit unions.</li>
<li><strong>A balance cap.</strong> The top rate applies only up to a limit. Money above the cap earns much less (or nothing), so a big balance is better off in savings or a certificate.</li>
<li><strong>Variable rates.</strong> The credit union can change the rate at any time. Check the rate page before you open the account, and again every few months.</li>
</ul>
<h2>Is it worth it?</h2>
<p>Do the arithmetic for your own balance. Say you keep $5,000 in a rewards account that pays 3.00% APY: that is roughly $150 a year, but only if you meet the requirements every month. Compare that with what the same money would earn in a high-yield savings account or a certificate, and with any fee you would pay in a month you miss. If you already use your debit card often and have pay deposited directly, rewards checking can be easy money. If you would have to change your habits, it may not be.</p>
<h2>Can you join?</h2>
<p>Some of these credit unions have a path that anyone in the US can use, often through a small association fee or donation. See <a href="../anyone-can-join/index.html">credit unions anyone can join</a> and our guide to <a href="../cost-to-join-credit-union/index.html">what it costs to join a credit union</a>.</p>
<h2>Is the money insured?</h2>
<p>Yes, at a federally insured credit union. Checking and other share accounts are covered by the NCUA's National Credit Union Share Insurance Fund up to $250,000 per share owner, per insured credit union, per ownership category. See our <a href="../ncua-insurance/index.html">NCUA insurance guide</a>.</p>"""),
        "standard-vs-promo-certificates": ("Standard vs. Promotional Certificates: Why Your Credit Union's 'Regular' CD Can Pay So Little", True, f"""<p class="lede">Many credit unions run two certificate menus side by side: a standard rate sheet that rarely changes and a short list of specials that pay far more. If you open a certificate without asking for the special, you can lock in a rate well below what the same credit union advertises on its home page.</p>
<h2>What we found on the rate sheets</h2>
<p>We read the certificate rates on each fully reviewed credit union's own website (rates as of {RATES_AS_OF}). Among the 26 we track, the standard 12-month certificate pays under 2.50% APY at: {_low_list}. Several of those same credit unions advertise specials well above that.</p>
<p>Here is every promotional certificate we found on the credit unions' own sites, next to their standard 12-month rate:</p>
{PROMO_TABLE}
<p class="note">Specials change often and some end without notice. We show them beside the standard rates and never use them to rank credit unions. Confirm the current rate with the credit union before you open an account.</p>
<h2>Why credit unions price certificates this way</h2>
<p>A special lets a credit union raise deposits for a particular term, often an odd one such as 7, 9, 15 or 19 months, without repricing every certificate it already holds. The standard sheet covers the terms it is not actively trying to fund, and those rates can sit well below the market. It is a pricing choice, not a sign the credit union is in trouble.</p>
<h2>The conditions to check before you open a special</h2>
<ul>
<li><strong>Odd terms.</strong> Specials often use non-standard terms. Make sure the maturity date suits you, because early withdrawal penalties usually apply.</li>
<li><strong>Relationship requirements.</strong> Some specials need a checking account, direct deposit or a balance elsewhere at the credit union.</li>
<li><strong>Minimums and maximums.</strong> A special may need a higher opening deposit or cap how much you can put in.</li>
<li><strong>New money only.</strong> Some specials apply only to funds not already on deposit at the credit union.</li>
<li><strong>What happens at maturity.</strong> Many certificates renew automatically into a standard term at the standard rate. Set a reminder to move the money or pick a new term when it matures.</li>
</ul>
<h2>How to avoid the low standard rate</h2>
<p>Look for a "specials" or "featured" section on the credit union's certificate page before choosing a term, and ask for the promotional rate if you apply at a branch. Compare against our <a href="../best-credit-union-cd-rates/index.html">best credit union CD rates</a> and the <a href="../rates/index.html">rates hub</a>. Share certificates at federally insured credit unions are covered by the NCUA up to $250,000 per share owner, per insured credit union, per ownership category; see our <a href="../ncua-insurance/index.html">NCUA insurance guide</a>.</p>
<h2>The bottom line</h2>
<p>At many credit unions the advertised certificate rate and the standard one are very different numbers. Check the specials, read the conditions, and plan for maturity so your money does not roll into a low standard rate.</p>"""),
        "credit-union-mergers": (f"Credit Union Mergers and Name Changes: What They Mean for Your Account ({YEAR})", True, """<p class="lede">Credit unions merge and rename more often than most members realize. If a letter just told you your credit union is becoming part of another one, or your app suddenly shows a new logo, here is what typically changes, what doesn't, and what to check.</p>
<h2>Recent mergers and renames among the credit unions we cover</h2>
<p>We re-check every credit union on this site against its own website and the NCUA's records. As of December 2026, these are the mergers, renames and charter changes among the credit unions we cover, each confirmed on the credit union's own announcements:</p>
<ul>
<li><strong>First Tech and DCU merged</strong> effective January 1, 2026. The combined credit union is First Technology Federal Credit Union, headquartered in San Jose, California. First Tech and DCU still operate as two divisions, with their own websites and routing numbers, until they fully combine operations. See our <a href="../reviews/first-tech/index.html">First Tech</a> and <a href="../reviews/dcu/index.html">DCU</a> reviews.</li>
<li><strong>Ent and Wings merged</strong> effective January 1, 2026. The combined credit union is Wings Credit Union, doing business as Ent Credit Union, and keeps headquarters in both Colorado Springs, Colorado, and Apple Valley, Minnesota. Ent's own website says Ent "has officially changed its name to Wings Credit Union" and keeps doing business as Ent Credit Union in Colorado while it moves to the new name. See <a href="../reviews/ent/index.html">Ent</a> and <a href="../reviews/wings-financial/index.html">Wings</a>.</li>
<li><strong>UFCU and MSUFCU agreed to combine</strong> (announced, not yet complete). University Federal Credit Union in Austin, Texas, announced on October 13, 2026 that it will combine with MSU Federal Credit Union, with the merger expected in summer 2027 pending regulatory and member approval. The combined credit union would use MSUFCU's charter and the corporate name University Federal Credit Union, operating as UFCU in Texas and MSUFCU in Michigan and Illinois. UFCU says members see no immediate changes. See <a href="../reviews/university-fcu/index.html">UFCU</a> and <a href="../reviews/msufcu/index.html">MSUFCU</a>.</li>
<li><strong>Greater Nevada merged into America First</strong> effective October 1, 2026, according to Greater Nevada's own announcement. It keeps the Greater Nevada Credit Union name as a division of America First Credit Union, headquartered in Riverdale, Utah. See <a href="../reviews/greater-nevada/index.html">Greater Nevada</a> and <a href="../reviews/america-first/index.html">America First</a>.</li>
<li><strong>Premier Members merged into Meritrust</strong>, with August 1, 2025 as the legal first day of the combined credit union, which now serves members in Kansas and Colorado. See <a href="../reviews/meritrust/index.html">Meritrust</a>.</li>
<li><strong>EastRise</strong> began as a merger: New England Federal Credit Union and Vermont State Employees Credit Union legally merged on January 1, 2023, then adopted the EastRise Credit Union name in 2024. See <a href="../reviews/new-england-fcu/index.html">EastRise</a>.</li>
<li><strong>Other mergers among the credit unions we cover</strong>, each from the credit union's own announcement: Ascent Credit Union merged into <a href="../reviews/goldenwest/index.html">Goldenwest</a> on June 1, 2026; UNIFY Financial Credit Union merged into <a href="../reviews/communityamerica/index.html">CommunityAmerica</a> on November 1, 2025, adding branches in Arkansas, California, Nevada, Tennessee and Texas; Louviers Federal Credit Union and <a href="../reviews/del-one/index.html">Del-One</a> became one legal organization on November 1, 2025; Mutual Savings Credit Union merged into <a href="../reviews/apco/index.html">Southern Energy</a> effective January 1, 2025; HUD Federal Credit Union has merged into <a href="../reviews/andrews/index.html">Andrews Federal</a>; True Sky Federal Credit Union of Oklahoma City merged into <a href="../reviews/rbfcu/index.html">RBFCU</a> on October 1, 2026, keeping the RBFCU name; and in 2026 Gateway Metro Federal Credit Union merged into <a href="../reviews/west-community/index.html">West Community</a> and Lincoln County Credit Union merged into <a href="../reviews/park-side/index.html">Park Side</a>.</li>
<li><strong>Approved or announced, not yet complete:</strong> Piedmont Advantage Credit Union's members voted to approve its merger with <a href="../reviews/truliant/index.html">Truliant</a>, which says it expects to welcome them in 2027 (NCUA's records now list Piedmont Advantage's charter as inactive); and <a href="../reviews/metro-boston/index.html">Metro Credit Union</a> and Members Plus Credit Union announced their intent to merge on April 2, 2026, with Metro as the continuing credit union; Members Plus members voted to approve it on December 14, 2026, and Metro says the two are to become one credit union on January 1, 2027, pending final regulatory approval. <a href="../reviews/consumers/index.html">Consumers Credit Union</a> and Scott Credit Union announced their intent to combine on October 1, 2026; Consumers says the legal merger is expected to take effect June 1, 2027, subject to regulatory approval and Scott Credit Union member approval. <a href="../reviews/suncoast/index.html">Suncoast Credit Union</a> announced on February 13, 2026 plans to merge with Launch Credit Union under the Suncoast name, with the merger expected in late 2026. NCUA's records now list Launch Credit Union's charter as inactive, which indicates the merger has taken effect. <a href="../reviews/lge-community/index.html">LGE Community Credit Union</a> says its merger with <a href="../reviews/ascend/index.html">Ascend Federal Credit Union</a> has member and regulatory approval and is expected to take legal effect on January 1, 2027, with LGE becoming a division of Ascend. <a href="../reviews/sharonview/index.html">Sharonview Federal Credit Union</a> and <a href="../reviews/vystar/index.html">VyStar</a> announced on December 8, 2026 plans to merge under the VyStar name, subject to regulatory approval and a Sharonview member vote. <a href="../reviews/sky/index.html">Sky Federal Credit Union</a> has proposed merging into <a href="../reviews/on-tap/index.html">On Tap Credit Union</a>; Sky says members vote in early 2027, with an expected effective date of May 1, 2027. SAFE Credit Union of Sacramento says its combination with <a href="../reviews/becu/index.html">BECU</a> has regulatory approval and its member vote has closed, and is awaiting final approval from California's Department of Financial Protection and Innovation; both plan to keep their own brands.</li>
<li><strong>Renames, same credit union:</strong> Bethpage Federal Credit Union became <a href="../reviews/bethpage/index.html">FourLeaf Federal Credit Union</a> (March 2025); APCO Employees Credit Union rebranded as <a href="../reviews/apco/index.html">Southern Energy Credit Union</a> (February 2025); Wescom Credit Union rebranded as <a href="../reviews/wescom/index.html">Wescom Financial</a> (April 2025); Teachers Credit Union in Indiana is now <a href="../reviews/teachers-indiana/index.html">Everwise Credit Union</a>; and Pelican State Credit Union in Louisiana dropped "State" to become <a href="../reviews/pelican-state/index.html">Pelican Credit Union</a>.</li>
<li><strong>Charter conversion:</strong> <a href="../reviews/citadel/index.html">Citadel</a> announced on March 2, 2026 that it had converted from a community charter to a federal multiple common bond charter, to broaden who can join.</li>
</ul>
<h2>Merger vs. rename: why the difference matters</h2>
<p>A <strong>rename</strong> is cosmetic. The legal entity, charter, insurance and your accounts stay the same; you mostly see a new logo, website address and card design.</p>
<p>A <strong>merger</strong> combines two credit unions into one legal institution with one NCUA charter. Even when both brands keep running for a while, they are a single insured credit union underneath.</p>
<h2>What a merger can mean for your deposit insurance</h2>
<p>NCUA share insurance covers up to $250,000 per share owner, per insured credit union, per ownership category. After a merger, the two former credit unions count as one insured institution, so balances you hold at both are added together. Coverage is usually not combined overnight: First Tech's merger FAQ, for example, described a six-month grace period after its January 1, 2026 merger before combined coverage applied. If your combined balance in any ownership category is near the limit, check your coverage with the credit union or at <a href="https://ncua.gov" rel="noopener">ncua.gov</a>, and ask how any transition period applies to your accounts.</p>
<h2>A checklist when your credit union merges or renames</h2>
<ul>
<li><strong>Account and routing numbers.</strong> Ask whether either will change and when. That determines whether you need to update direct deposits and automatic payments.</li>
<li><strong>Cards and apps.</strong> New debit cards, a new app or new online-banking credentials are common during conversions. Watch for official notices, and never give login details to anyone who contacts you about "updating" your account.</li>
<li><strong>Rates and fees.</strong> The combined credit union may move to one rate sheet and fee schedule. Existing certificates usually keep their rate until maturity, but confirm it.</li>
<li><strong>Membership.</strong> Current members normally stay members. Eligibility for new members can widen after a merger or a charter change, as Citadel's conversion shows.</li>
<li><strong>Bookmarks.</strong> Use the credit union's new official site, and type it yourself rather than following links in unexpected emails or texts.</li>
</ul>
<h2>The bottom line</h2>
<p>A rename changes little beyond the branding. A merger can change your account details, your rates and how much of your money is insured, so read the member notices and confirm the specifics with the credit union. For the current status of any credit union, check our <a href="../credit-unions/index.html">directory</a> or the NCUA's credit union locator.</p>"""),
        "methodology": ("How We Review Credit Unions", True, """
<p>Every credit union on this site is evaluated against the same checklist, by the same reviewer, with no input from the institutions themselves. Here's exactly what we look at.</p>
<h2>The five factors</h2>
<p><strong>1. Deposit rates.</strong> We compare savings, money market, and certificate rates against national credit union and bank averages. We care most about rates on the accounts ordinary members actually use — not promotional teasers with fine-print requirements.</p>
<p><strong>2. Loan pricing.</strong> Auto loans, mortgages, credit cards, and personal loans, compared against market averages. Federal credit unions' 18% rate ceiling on most loans is a real consumer protection, and we note where institutions price well below it.</p>
<p><strong>3. Fees.</strong> Monthly maintenance fees, overdraft charges, ATM policies, and the sneaky stuff — inactivity fees, paper statement charges. Free checking with no minimums earns points; fee-riddled accounts lose them.</p>
<p><strong>4. Membership accessibility.</strong> How easy is it to actually join? Statewide community charters and anyone-can-join paths score high. We verify every eligibility claim against the credit union's own membership page and record the date.</p>
<p><strong>5. Digital experience.</strong> App store ratings, online account opening, remote deposit, and digital wallet support. Credit unions are co-ops, not tech companies — but in 2026 a usable app is table stakes.</p>
<h2>How we score</h2>
<p>Every credit union we review in full gets a score from 1 to 5 on each of five factors. The overall rating is a weighted average, shown as stars and a number on the review and in our comparison tables:</p>
<p><strong>Rates (30%).</strong> Deposit APYs (savings, money market, certificates) and loan APRs versus national averages. The single heaviest factor, because rates are where the member-owned model shows up in your pocket.</p>
<p><strong>Fees (20%).</strong> Monthly maintenance, overdraft, ATM, and the sneaky stuff. Free checking with no minimums scores high.</p>
<p><strong>Membership access (20%).</strong> How easy it is to actually join. Anyone-can-join and statewide community charters score high; narrow employer-only fields score lower — a great credit union you can't join isn't much use to you.</p>
<p><strong>Digital experience (15%).</strong> App ratings, online account opening, remote deposit, and digital wallet support.</p>
<p><strong>Products (15%).</strong> Breadth and quality of the lineup — checking, savings, lending, business services.</p>
<p>We publish the per-factor breakdown on every review so you can see exactly where a score comes from and weight it for your own priorities — someone who only wants a CD can ignore the digital score, for instance.</p>
<p class="note">Scores are editorial assessments, not the credit unions' own claims, and no institution can pay to raise one. They're anchored to the rate and fee data we track and re-checked when that data changes.</p>
<h2>What we don't do</h2>
<p>We don't accept payment for placement in our rankings. We don't let affiliate relationships (disclosed on every page where they exist) influence scores. We don't copy press releases. And we don't pretend to be comprehensive: with over 4,000 credit unions in America, we focus on the 100 most significant and most joinable.</p>
<h2>Verification and updates</h2>
<p>Each data page carries a "last verified" date. Rates change weekly at some institutions, so we treat our rate descriptions as directional and always tell you to confirm current numbers before opening an account. Membership requirements, donation amounts, and fee schedules are re-checked on a rolling basis.</p>
<p>See also our <a href="../contact/index.html">contact page</a>.</p>"""),
        "how-we-make-money": ("How We Make Money", True, """
<p>CreditUnionReviewer.com is reader-supported. Full transparency on how this site pays for itself:</p>
<h2>Display advertising</h2>
<p>Most pages carry display ads. Advertisers don't choose where they appear, can't buy placement in our rankings, and have no contact with our editorial process.</p>
<h2>Affiliate partnerships</h2>
<p>A small number of credit unions and online banks offer affiliate programs. When you open an account through one of those links, we may earn a commission — at no cost to you, and frequently with a better signup offer than walking in cold. Affiliate links are disclosed on every page that contains them.</p>
<h2>What money never buys here</h2>
<p>Rankings. Review scores. Pros-and-cons lists. The order of any table. Most credit unions we review — including some of our highest-rated — pay us nothing at all, which is the structural reality of this niche: credit unions are not-for-profits and most don't run affiliate programs. We'd rather recommend the right institution that pays us nothing than the wrong one that pays us well, because this site only works if you trust it.</p>
<h2>What we are not</h2>
<p>We are not financial advisors, and nothing here is individualized financial advice. We're a review publication. For decisions involving significant money, talk to a licensed professional.</p>"""),
        "about": ("About Credit Union Reviewer", False, """
<p>Credit Union Reviewer exists because the credit union industry has a discovery problem: the institutions with the best rates in American consumer finance are also the hardest to figure out. Can you join? What's a field of membership? Is NCUA insurance real insurance? Most financial media skips credit unions entirely because — frankly — there's little affiliate money in covering them. We cover them anyway.</p>
<h2>Who writes this site</h2>
<div class="author-box"><div class="author-avatar">NB</div><div>
<p class="author-name">Nathan Blake, Editor</p>
<p class="author-bio">Nathan has spent a decade writing about consumer banking — fee schedules, rate sheets, deposit insurance rules, and the fine print most people reasonably never read. He's a credit union member himself, reviews every institution on this site against the same five-factor checklist, and maintains the verification dates on every data page. He is not a financial advisor, and this site doesn't give individualized financial advice.</p>
</div></div>
<h2>What we believe</h2>
<p>Three things. Credit unions are underrated and under-covered. Membership eligibility is far easier than most people assume — and telling people exactly how to get in is the single most useful thing a site like this can do. And honest coverage means saying when a bank is the better choice, which we do.</p>
<p>See our <a href="../methodology/index.html">methodology</a> and <a href="../how-we-make-money/index.html">how we make money</a> for the details.</p>"""),
        "contact": ("Contact Us", False, """
<p>This site does not currently accept messages. We removed our contact form on December 22, 2026, and there is no form, sign-up or login anywhere on CreditUnionReviewer.com.</p>
<p><strong>We never ask for personal or account information.</strong> If a page, email or caller claims to be Credit Union Reviewer and asks for your name, password, account number or Social Security number, it is not us.</p>
<p>Need help with an account or application? Use the phone number or website printed on your card or statement, or look the credit union up in the <a href="https://mapping.ncua.gov/">NCUA's official credit union locator</a>.</p>
<p>Credit Union Reviewer is an independent publication. We are not a credit union or a bank, and we are not affiliated with the NCUA.</p>
<p class="note">We can't provide individualized financial advice, account support for any credit union, or assistance with membership applications — contact the institution directly for those.</p>"""),
        "privacy": ("Privacy Policy", False, """
<p><em>Effective date: December 22, 2026</em></p>
<p>This Privacy Policy describes how CreditUnionReviewer.com ("we," "us") handles information when you visit this site.</p>
<h2>Information we collect</h2>
<p><strong>Analytics data.</strong> We use Google Analytics to understand aggregate site usage: pages visited, approximate location, device type, and referral source. This data is collected via cookies and similar technologies and does not directly identify you.</p>
<p><strong>No forms.</strong> This site has no contact form, sign-up or login, so we do not collect your name or email address.</p>
<p><strong>Advertising data.</strong> We use Google AdSense and may use other third-party advertising vendors. <strong>Google and other third-party vendors use cookies to serve ads based on a user's prior visits to this website and other websites.</strong> Google's use of advertising cookies enables it and its partners to serve ads to you based on your visits to this site and/or other sites on the internet. These partners have their own privacy policies governing their data use.</p>
<h2>What we don't collect</h2>
<p>We never ask for or store financial account numbers, Social Security numbers, or credit information. Any site claiming to be us and requesting such information is fraudulent. When you click through to a credit union or bank, their privacy policy governs from that point.</p>
<h2>Cookies and your choices</h2>
<p>We use <strong>Google Analytics</strong> to measure aggregate site usage, and advertising cookies as described above. You can block or delete cookies through your browser settings, and you can opt out of Google Analytics with Google's <a href="https://tools.google.com/dlpage/gaoptout">browser add-on</a>.</p>
<p>You may opt out of personalized advertising at <a href="https://adssettings.google.com">https://adssettings.google.com</a> (Google Ads Settings) or <a href="https://www.aboutads.info">https://www.aboutads.info</a> (Digital Advertising Alliance). Opting out does not remove ads; it makes them less tailored to you.</p>
<h2>Third-party links</h2>
<p>This site links to credit unions, banks, and other external sites. We're not responsible for their content or privacy practices.</p>
<h2>Children</h2>
<p>This site is not directed at children under 13, and we do not knowingly collect their information.</p>
<h2>Changes and contact</h2>
<p>We may update this policy; the effective date above reflects the latest revision. See our <a href="../contact/index.html">contact page</a>.</p>"""),
        "terms": ("Terms of Use", False, """
<p><em>Effective date: June 7, 2026</em></p>
<h2>Acceptance</h2>
<p>By using CreditUnionReviewer.com, you agree to these terms. If you don't agree, please don't use the site.</p>
<h2>Not financial advice</h2>
<p>All content on this site is for general informational and editorial purposes only. We are not financial advisors, brokers, or fiduciaries, and nothing here constitutes individualized financial, legal, or tax advice. Decisions about where to bank, save, or borrow are yours alone; consult a licensed professional for advice specific to your situation.</p>
<h2>Accuracy and rates</h2>
<p>We work hard to keep information current and date-stamp our verifications, but rates, fees, membership requirements, and product terms change constantly and without notice to us. The credit union's or bank's own website and disclosures always control. We make no warranty that any information on this site is accurate, complete, or current at the moment you read it.</p>
<h2>Affiliate relationships</h2>
<p>Some links are affiliate links, disclosed on the pages where they appear and described in <a href="../how-we-make-money/index.html">How We Make Money</a>.</p>
<h2>Intellectual property</h2>
<p>Site content is owned by us or licensed to us. You may share links and brief quotations with attribution; republishing substantial portions requires written permission. Credit union names and logos belong to their respective owners; their appearance here is editorial and implies no endorsement in either direction.</p>
<h2>Limitation of liability</h2>
<p>To the maximum extent permitted by law, we are not liable for any damages arising from your use of this site or reliance on its content, including decisions made about financial products.</p>
<h2>Changes</h2>
<p>We may revise these terms at any time by updating this page. Continued use after changes constitutes acceptance.</p>"""),
        "cookies": ("Cookie Policy", False, """
<p><em>Effective date: December 22, 2026</em></p>
<p>This Cookie Policy explains how CreditUnionReviewer.com uses cookies and similar technologies, and how you can control them. It supplements our <a href="../privacy/index.html">Privacy Policy</a>.</p>
<h2>What cookies are</h2>
<p>Cookies are small text files a website stores on your device. They let a site remember actions and preferences (like your cookie choice) and help us understand how the site is used. Similar technologies include local storage and pixels.</p>
<h2>The cookies we use</h2>
<p><strong>Essential.</strong> A single small entry remembers whether you accepted or declined non-essential cookies, so we don't ask again on every page. This is required for the site to honor your choice and is always active.</p>
<p><strong>Analytics (optional).</strong> If you accept, we use Google Analytics (GA4) to measure aggregate, de-identified usage — pages viewed, approximate region, device type, referral source — with IP anonymization enabled. These cookies do not load unless you accept.</p>
<p><strong>Advertising (optional).</strong> Pages may display ads, and advertising partners may set cookies to limit repetition and measure performance. Where required, these load only with your consent. Affiliate links may set a cookie to attribute a referral if you open an account; this carries no extra cost to you.</p>
<h2>Your choices</h2>
<p>You can block or delete cookies in your browser settings. You can opt out of Google Analytics with Google's <a href="https://tools.google.com/dlpage/gaoptout">browser add-on</a>, and opt out of personalized advertising at <a href="https://adssettings.google.com">adssettings.google.com</a> (Google Ads Settings), <a href="https://www.aboutads.info">aboutads.info</a> (Digital Advertising Alliance), and <a href="https://www.youronlinechoices.eu">youronlinechoices.eu</a> (EU). Opting out does not remove ads; it makes them less tailored. See our <a href="../privacy/index.html">Privacy Policy</a> for how Google and other vendors use advertising cookies.</p>
<h2>Changes</h2>
<p>We may update this policy; the effective date above reflects the latest revision. See our <a href="../contact/index.html">contact page</a>.</p>
<p class="note">This is a general, good-faith cookie notice. If you operate in a strict-consent jurisdiction (EU/UK) or your ad network requires a certified consent management platform, pair this with an IAB-TCF-compliant CMP before relying on it for legal compliance.</p>"""),
        "disclaimer": ("Disclaimer", False, """
<p><em>Effective date: June 7, 2026</em></p>
<h2>Not financial advice</h2>
<p>CreditUnionReviewer.com is an independent publisher of consumer-banking information. Everything on this site is general, editorial information — not individualized financial, legal, tax, or investment advice. We are not a credit union, bank, broker, or financial advisor, and we have no fiduciary relationship with you. Decisions about where to bank, save, or borrow are yours; for advice specific to your situation, consult a licensed professional.</p>
<h2>Accuracy and rates</h2>
<p>We work to keep information current and stamp our pages with verification dates, but rates, APYs, APRs, fees, membership requirements, and product terms change frequently and without notice to us. Rate and rating figures shown are representative and for comparison only. The credit union's or bank's own website and disclosures always control. We make no warranty that any information here is accurate, complete, or current at the moment you read it, and ratings reflect our editorial assessment, not a guarantee of any outcome.</p>
<h2>Advertiser disclosure</h2>
<p>This site is reader-supported. We display ads and some links are affiliate links, meaning we may earn a commission — at no cost to you — if you open an account through them. Compensation never determines our rankings, ratings, or which credit unions we cover; many institutions we rate highly pay us nothing. See <a href="../how-we-make-money/index.html">How We Make Money</a> for full detail.</p>
<h2>Deposit insurance</h2>
<p>Federally insured credit unions are insured by the NCUA up to $250,000 per share owner, per insured credit union, per account ownership category. A small number of credit unions carry private (non-federal) insurance; verify any institution's status at ncua.gov before relying on coverage.</p>
<h2>Third-party links</h2>
<p>We link to credit unions, banks, and other external sites for your convenience. We don't control and aren't responsible for their content, products, or practices, and a link is not an endorsement.</p>"""),
        "disclosure": ("Advertiser Disclosure", False, """
<p><em>Last updated: June 7, 2026</em></p>
<p>CreditUnionReviewer.com is free to read and supported by advertising and affiliate relationships. This page explains, in plain terms, how the site may earn money and how that does — and does not — affect what you read.</p>
<h2>How we may earn money</h2>
<p><strong>Advertising.</strong> We display ads served by third-party networks, including Google AdSense. Ad revenue depends on page views, not on what you buy, and advertisers have no say in our reviews, ratings, or rankings.</p>
<p><strong>Affiliate and referral links.</strong> Some outbound links — the "Visit credit union," "Open account," and "Apply" buttons on our reviews and comparison pages — may be affiliate or referral links. If you open an account or take another qualifying action after clicking one, we may earn a commission or referral fee, <strong>at no additional cost to you</strong>. When a link is an affiliate link, it is marked with <code>rel="sponsored"</code>. Where a credit union has no affiliate program, the same button simply points to its official membership page and earns us nothing.</p>
<h2>What compensation never changes</h2>
<p>Payment never buys a place on this site, a higher star rating, or a better ranking. Our five-factor scores (rates, fees, membership access, digital experience, and products) are editorial assessments reached the same way for every institution, and many credit unions we rate highly pay us nothing at all. See our <a href="../methodology/index.html">methodology</a> and <a href="../how-we-make-money/index.html">how we make money</a> for the full picture.</p>
<h2>Not financial advice</h2>
<p>Nothing on this site is individualized financial advice, and rates and terms change — always confirm current details with the credit union before you act. See our <a href="../disclaimer/index.html">full disclaimer</a>, <a href="../privacy/index.html">privacy policy</a>, and <a href="../terms/index.html">terms of use</a>.</p>"""),
    }

    for slug, (h1, byline, body) in simple_pages.items():
        path = f"{slug}/index.html"
        url = f"{BASE_URL}/{slug}/"
        descs = {
            "methodology": "How Credit Union Reviewer evaluates credit unions: the five-factor checklist, verification process, and what money never buys in our rankings.",
            "how-we-make-money": "Full transparency: how CreditUnionReviewer.com earns revenue through ads and affiliate links — and why money never influences our rankings.",
            "about": "About Credit Union Reviewer: independent, plain-English credit union reviews written for members, not banks. Meet the editor and our editorial principles.",
            "contact": "Contact information for Credit Union Reviewer, an independent publication. We have no forms or logins and never ask for personal or account information.",
            "privacy": "Privacy policy for CreditUnionReviewer.com: what we collect, what we never collect, and your choices.",
            "terms": "Terms of use for CreditUnionReviewer.com, including our not-financial-advice and accuracy disclaimers.",
            "cookies": "Cookie Policy for CreditUnionReviewer.com: the essential, analytics, and advertising cookies we use and how to control them.",
            "disclaimer": "Disclaimer for CreditUnionReviewer.com: not financial advice, rate accuracy, advertiser disclosure, and NCUA insurance notes.",
            "cost-to-join-credit-union": "What it actually costs to join a credit union: share deposits, one-time membership fees, and the donations or association dues behind anyone-can-join paths, with a table for every open-membership credit union we cover.",
            "new-money-certificates": "What a new-money certificate special is, which specials at the big credit unions require new money, how each defines it, and how to make sure your deposit qualifies.",
            "credit-union-member-payouts": "Which credit unions return earnings to members as year-end bonus dividends, rebates or profit payouts, what each has announced, and the conditions to qualify.",
            "credit-union-mortgage-points": "How discount points and origination fees change a mortgage APR, which 30-year quotes at the big credit unions include them, and how to work out whether paying points is worth it.",
            "credit-union-auto-loan-rates": "The lowest new-car loan APR each big credit union advertises on its own site, what a $30,000 loan costs at each rate, and how to get the best rate.",
            "credit-union-rewards-checking": "Which credit unions pay the most on rewards checking, the monthly requirements and balance caps behind each rate, and how to tell whether it is worth it for you.",
            "standard-vs-promo-certificates": "Why the standard certificate at many credit unions pays a fraction of the advertised special, which credit unions we found doing it, and the conditions to check first.",
            "credit-union-mergers": "First Tech + DCU, Ent + Wings, Greater Nevada + America First, Bethpage to FourLeaf and more: recent credit union mergers and renames, and what they mean for your accounts and NCUA coverage.",
            "disclosure": "Advertiser disclosure for CreditUnionReviewer.com: how the site earns money through ads and affiliate links, and why that never changes our ratings or rankings.",
        }
        render(
            "simple.html", path,
            title=f"{h1} | Credit Union Reviewer",
            meta_description=descs[slug], depth=1,
            schemas=[article_schema(h1, descs[slug], url),
                     breadcrumb_schema([{"name": "Home", "href": ""},
                                        {"name": h1, "href": f"{slug}/"}])],
            breadcrumbs=[{"name": "Home", "href": "index.html"},
                         {"name": h1, "href": f"{slug}/index.html"}],
            page_h1=h1, show_byline=byline, body=body,
        )

    # ---------- Category roundups ----------
    CAT_FAQS = {
        "cd-rates": [
            {"q": "Do credit unions have better CD rates than banks?", "a": "On average, yes. Credit union share certificates have historically out-yielded comparable bank CDs because credit unions return earnings to members. The best online bank CDs are competitive, so compare both before locking in a term."},
            {"q": "Are credit union CDs (share certificates) NCUA insured?", "a": "Yes. Share certificates are insured by the NCUA up to $250,000 per share owner, per credit union, per ownership category — the same protection as a bank CD under FDIC."},
            {"q": "What's an early withdrawal penalty on a credit union CD?", "a": "Pulling money out before the term ends typically forfeits some interest — often a set number of months' dividends depending on the term. Always check the specific penalty before opening."},
        ],
        "auto-loans": [
            {"q": "Why are credit union auto loan rates lower?", "a": "Credit unions are not-for-profit and return earnings to members as lower loan rates. Federal credit unions also face an 18% cap on most loan rates, which keeps pricing in check."},
            {"q": "Can I get pre-approved before car shopping?", "a": "Most credit unions offer auto loan pre-approval, which lets you shop like a cash buyer and gives you a rate to beat at the dealer. It's one of the biggest advantages of financing through a credit union."},
            {"q": "Should I refinance my auto loan with a credit union?", "a": "If your current rate is high — common with dealer financing — a credit union refinance can cut your rate and payment. Compare the new APR and any fees against your existing loan."},
        ],
        "checking": [
            {"q": "What is rewards checking?", "a": "A checking account that pays a high APY (sometimes 3–5%+) on balances up to a cap, if you meet monthly requirements like a set number of debit transactions and e-statements. Great if you can hit the hoops reliably."},
            {"q": "Do credit unions really offer free checking?", "a": "Many do — with no monthly fee and no minimum balance — which is increasingly rare at large banks. Watch for overdraft and out-of-network ATM fees, which can still apply."},
            {"q": "Can I use ATMs nationwide with a credit union?", "a": "Usually yes. Most credit unions belong to surcharge-free ATM networks (like CO-OP) with tens of thousands of machines, and many rebate out-of-network ATM fees."},
        ],
        "savings": [
            {"q": "Are credit union savings rates better than banks?", "a": "Often, though the top online banks are very competitive. The smart move is to compare a credit union's APY against the best online savings rate before deciding."},
            {"q": "What's the difference between a share account and savings?", "a": "At a credit union, your basic savings account is called a 'share account,' and the small balance in it represents your ownership stake. Functionally it works like a bank savings account."},
            {"q": "Is there a limit on savings withdrawals?", "a": "Federal limits on savings withdrawals were relaxed in 2020, but individual credit unions may set their own transfer limits. Check the account disclosure."},
        ],
        "mortgages": [
            {"q": "Are credit union mortgage rates lower?", "a": "Credit unions often have lower fees and competitive rates, and many keep loans in-house rather than selling them. Always compare a Loan Estimate from a credit union against at least one other lender."},
            {"q": "Do credit unions offer first-time homebuyer programs?", "a": "Many do, including low-down-payment and no-PMI options. These programs vary widely by institution, so ask specifically."},
            {"q": "Can I get a mortgage if I just joined?", "a": "Usually yes — you typically just need to be a member when you apply. Joining can be as simple as opening a share account with a small deposit."},
        ],
        "beginners": [
            {"q": "What do I need to open my first credit union account?", "a": "A government ID, your Social Security number, proof of address, and a small opening deposit (often just $5). The whole process takes about 10–15 minutes online at most credit unions."},
            {"q": "Will opening a credit union account hurt my credit?", "a": "Opening a deposit account generally doesn't affect your credit score. Some credit unions run a soft check or ChexSystems review, which doesn't impact your score."},
            {"q": "Which credit union is easiest to join?", "a": "The ones flagged 'anyone can join' on our site — they accept members nationwide through a small one-time donation or free association membership. See our anyone-can-join list."},
        ],
        "nationwide": [
            {"q": "Which credit unions can anyone in the US join?", "a": "Quite a few — including PenFed, Alliant, DCU, and others — usually through a one-time charity donation of $5–$25 or a free association membership. See our full verified anyone-can-join list."},
            {"q": "Is joining a nationwide credit union worth it?", "a": "If you want top rates without a location or employer requirement, yes. Many of the best-rate credit unions in America are nationally joinable."},
            {"q": "Do nationwide credit unions have branches near me?", "a": "Some are largely digital, but most belong to shared branching and ATM networks giving members access to thousands of physical locations nationwide."},
        ],
        "small-business": [
            {"q": "Can a small business bank at a credit union?", "a": "Yes — many credit unions offer business checking, savings, lending, and merchant services, often with lower fees than banks. You'll typically need to be an eligible member."},
            {"q": "Do credit unions do SBA loans?", "a": "Many participate in SBA lending programs and offer business term loans and lines of credit. Larger or more complex commercial needs may still be better served by a bank."},
            {"q": "Are business deposits NCUA insured?", "a": "Yes. Business accounts at federally insured credit unions are covered by the NCUA, generally up to $250,000 per account ownership category."},
        ],
    }
    for cat in CATEGORIES:
        picks = [by_slug[s] for s in
                 # preserve the curated order from the data tagging
                 [c["slug"] for c in CUS if cat["key"] in c.get("categories", [])]]
        # order picks: full tier first, then by assets desc, anyone-can-join nudged up
        picks.sort(key=lambda c: (c["tier"] != "full", not c["fom"]["anyone_can_join"],
                                  -c.get("assets_b_approx", 0)))
        # for rate-driven roundups, sort by the rate (APR ascending, APY descending)
        if cat.get("rate_col"):
            col = cat["rate_col"]
            ascending = col.endswith("_apr")
            rated_picks = [c for c in picks if c.get("rates") and c["rates"].get(col) is not None]
            unrated = [c for c in picks if c not in rated_picks]
            rated_picks.sort(key=lambda c: c["rates"][col], reverse=not ascending)
            picks = rated_picks + unrated
        path = f"{cat['slug']}/index.html"
        url = f"{BASE_URL}/{cat['slug']}/"
        cat_full = dict(cat, faqs=CAT_FAQS[cat["key"]])
        desc = (cat["lede"][:155]).rsplit(" ", 1)[0] + "…" if len(cat["lede"]) > 155 else cat["lede"]
        render(
            "category.html", path,
            title=f"{cat['h1']} | Credit Union Reviewer",
            meta_description=desc, depth=1, og_type="article",
            schemas=[article_schema(cat["h1"], desc, url),
                     faq_schema(CAT_FAQS[cat["key"]]),
                     breadcrumb_schema([{"name": "Home", "href": ""},
                                        {"name": "Guides", "href": "guides/"},
                                        {"name": cat["card_title"], "href": f"{cat['slug']}/"}])],
            breadcrumbs=[{"name": "Home", "href": "index.html"},
                         {"name": "Guides", "href": "guides/index.html"},
                         {"name": cat["card_title"], "href": f"{cat['slug']}/index.html"}],
            cat=cat_full, picks=picks,
        )

    # ---------- Guides hub ----------
    render(
        "guides_index.html", "guides/index.html",
        title="Credit Union Roundups & Guides | Credit Union Reviewer",
        cu_count=len(CUS),
        meta_description="The best credit unions for CDs, auto loans, checking, savings, mortgages, small business, and more — plus our core guides to joining and NCUA insurance.",
        depth=1,
        schemas=[breadcrumb_schema([{"name": "Home", "href": ""},
                                    {"name": "Guides", "href": "guides/"}])],
        breadcrumbs=[{"name": "Home", "href": "index.html"},
                     {"name": "Guides", "href": "guides/index.html"}],
        cats=CATEGORIES,
    )

    # ---------- Can I join? finder ----------
    finder_data = [{
        "slug": c["slug"], "name": c["name"], "state": c["hq_state"],
        "hq_city": c["hq_city"], "members": c["members_fmt"],
        "acj": c["fom"]["anyone_can_join"],
        "path": c["fom"]["easy_path"], "summary": c["fom"]["summary"],
    } for c in CUS]
    # anyone-can-join first in the finder payload
    finder_data.sort(key=lambda c: (not c["acj"], c["name"]))
    url = f"{BASE_URL}/can-i-join/"
    render(
        "finder.html", "can-i-join/index.html",
        title="Can I Join? Credit Union Membership Finder | Credit Union Reviewer",
        meta_description="Find the credit unions you can join. Pick your state and connections to see open-membership and local credit unions you most likely qualify for.",
        depth=1, og_type="article",
        schemas=[article_schema("Can I Join? Credit Union Membership Finder",
                                "Find credit unions you qualify for by state and connection.", url),
                 breadcrumb_schema([{"name": "Home", "href": ""},
                                    {"name": "Can I Join?", "href": "can-i-join/"}])],
        breadcrumbs=[{"name": "Home", "href": "index.html"},
                     {"name": "Can I Join?", "href": "can-i-join/index.html"}],
        finder_json=json.dumps(finder_data, ensure_ascii=False),
        state_names_json=json.dumps(STATE_NAMES, ensure_ascii=False),
    )

    # ---------- Comparison pages ----------
    for m in matchups:
        a, b = by_slug[m["a"]], by_slug[m["b"]]
        path = f"compare/{m['slug']}/index.html"
        url = f"{BASE_URL}/compare/{m['slug']}/"
        title = f"{a['name']} vs {b['name']}: {YEAR} Comparison | Credit Union Reviewer"
        desc = (f"{a['name']} vs {b['name']}: membership, rates, and which credit union "
                f"is the better fit in {YEAR}. An honest side-by-side comparison.")[:158]
        render(
            "compare.html", path,
            title=title, meta_description=desc, depth=2, og_type="article",
            schemas=[article_schema(f"{a['name']} vs {b['name']}", desc, url),
                     faq_schema(m["faqs"]),
                     breadcrumb_schema([{"name": "Home", "href": ""},
                                        {"name": "Comparisons", "href": "compare/"},
                                        {"name": f"{a['name']} vs {b['name']}", "href": f"compare/{m['slug']}/"}])],
            breadcrumbs=[{"name": "Home", "href": "index.html"},
                         {"name": "Comparisons", "href": "compare/index.html"},
                         {"name": f"{a['name']} vs {b['name']}", "href": f"compare/{m['slug']}/index.html"}],
            a=a, b=b, m=m,
        )

    render(
        "compare_index.html", "compare/index.html",
        title="Credit Union Comparisons (Head-to-Head) | Credit Union Reviewer",
        meta_description="Head-to-head credit union comparisons — Navy Federal vs PenFed, PenFed vs Alliant, and more. See which credit union wins on rates, access, and fit.",
        depth=1,
        schemas=[breadcrumb_schema([{"name": "Home", "href": ""},
                                    {"name": "Comparisons", "href": "compare/"}])],
        breadcrumbs=[{"name": "Home", "href": "index.html"},
                     {"name": "Comparisons", "href": "compare/index.html"}],
        matchups=matchups,
    )

    # ---------- Glossary ----------
    gloss_terms = [{"id": t[0], "term": t[1], "def": t[2]} for t in GLOSSARY]
    gloss_schema = {
        "@context": "https://schema.org", "@type": "DefinedTermSet",
        "name": "Credit Union Glossary", "url": f"{BASE_URL}/glossary/",
        "hasDefinedTerm": [{"@type": "DefinedTerm", "name": t[1], "description": t[2]} for t in GLOSSARY],
    }
    render(
        "glossary.html", "glossary/index.html",
        title="Credit Union Glossary: Key Terms Explained | Credit Union Reviewer",
        meta_description="A plain-English glossary of credit union terms: share accounts, dividends, field of membership, NCUA, share certificates, rewards checking, and more.",
        depth=1,
        schemas=[gloss_schema,
                 breadcrumb_schema([{"name": "Home", "href": ""},
                                    {"name": "Glossary", "href": "glossary/"}])],
        breadcrumbs=[{"name": "Home", "href": "index.html"},
                     {"name": "Glossary", "href": "glossary/index.html"}],
        terms=gloss_terms,
    )

    # ---------- Rates hub ----------
    rates_faqs = [
        {"q": "How often do credit union rates change?", "a": "Deposit rates (savings, CDs) can change monthly or faster, and loan rates move with the broader market. Always confirm the current rate on the credit union's site — the figures here are representative and dated."},
        {"q": "Are credit union rates better than banks?", "a": "On average, credit unions beat traditional banks on savings, CDs, and loan rates because they return earnings to members. The best online banks are competitive on deposits, so compare both."},
        {"q": "Why do some savings APYs only apply to small balances?", "a": "A few credit unions advertise a very high APY that only applies up to a cap (for example, the first $1,000). Above the cap, the rate drops to a standard level. Check the cap before assuming the headline rate applies to your whole balance."},
        {"q": "Can I trust an advertised loan APR?", "a": "Advertised 'from' APRs assume excellent credit and often require autopay or other conditions. Your actual rate depends on your credit profile, loan term, and the vehicle or property."},
    ]
    url = f"{BASE_URL}/rates/"
    render(
        "rates.html", "rates/index.html",
        title=f"Credit Union Rates {YEAR}: Savings, CDs, Checking & Auto Loans",
        meta_description=f"Compare savings, money market, CD, rewards-checking, and auto loan rates across top US credit unions. Sortable tables, updated for {YEAR}.",
        depth=1, og_type="article",
        schemas=[article_schema("Credit Union Rates", "Compare deposit and loan rates across top credit unions.", url),
                 faq_schema(rates_faqs),
                 breadcrumb_schema([{"name": "Home", "href": ""},
                                    {"name": "Rates", "href": "rates/"}])],
        breadcrumbs=[{"name": "Home", "href": "index.html"},
                     {"name": "Rates", "href": "rates/index.html"}],
        rated=RATED, rates_disclaimer=RATES_DISCLAIMER, faqs=rates_faqs,
        by_savings=sorted(RATED, key=lambda c: -c["rates"]["savings_apy"]),
        by_cd=sorted(RATED, key=lambda c: -c["rates"]["cd_12"]),
        by_checking=sorted(RATED, key=lambda c: (c["rates"].get("checking_apy") is None, -(c["rates"].get("checking_apy") or 0))),
        by_auto=sorted(RATED, key=lambda c: c["rates"]["auto_new_apr"]),
    )

    # ---------- Auto loan calculator (standalone) ----------
    calc_faqs = [
        {"q": "How is the monthly payment calculated?", "a": "It uses the standard amortizing-loan formula based on your principal, the monthly interest rate (APR divided by 12), and the number of months. The result is a fixed payment that fully pays off the loan over the term."},
        {"q": "Does a longer term save me money?", "a": "It lowers the monthly payment but increases total interest, often substantially. A lower APR is usually a far better lever than a longer term."},
        {"q": "Why use a credit union for an auto loan?", "a": "Credit unions frequently price auto loans below banks, and federal credit unions cap most loan rates at 18%. A lower APR directly reduces both your payment and total interest."},
        {"q": "Is the pre-filled APR a real quote?", "a": "No — it's the lowest representative new-auto rate among the credit unions we review, provided as a realistic starting point. Get an actual pre-approval for your real rate."},
    ]
    url = f"{BASE_URL}/auto-loan-calculator/"
    render(
        "autocalc_page.html", "auto-loan-calculator/index.html",
        title=f"Auto Loan Payment Calculator ({YEAR}) | Credit Union Reviewer",
        meta_description="Free auto loan calculator: estimate your monthly car payment and total interest by loan amount, term, and APR. See how a lower credit union rate saves you money.",
        depth=1, og_type="article",
        schemas=[article_schema("Auto Loan Payment Calculator", "Estimate monthly car payments and total interest.", url),
                 faq_schema(calc_faqs),
                 breadcrumb_schema([{"name": "Home", "href": ""},
                                    {"name": "Auto Loan Calculator", "href": "auto-loan-calculator/"}])],
        breadcrumbs=[{"name": "Home", "href": "index.html"},
                     {"name": "Auto Loan Calculator", "href": "auto-loan-calculator/index.html"}],
        faqs=calc_faqs,
    )

    # ---------- Mortgage calculator (standalone) ----------
    mtg_faqs = [
        {"q": "Does this include taxes and insurance?", "a": "No — it shows principal and interest only. Your full monthly payment also includes property taxes, homeowners insurance, PMI (if you put down less than 20%), and any HOA dues."},
        {"q": "How much does the interest rate matter?", "a": "A lot. Over 30 years, even a half-point difference in rate can change total interest by tens of thousands of dollars. It's worth comparing a credit union's rate against other lenders."},
        {"q": "Should I choose a 15- or 30-year term?", "a": "A 15-year loan has higher monthly payments but far less total interest and builds equity faster. A 30-year loan lowers the monthly payment at the cost of more interest. Try both in the calculator."},
        {"q": "Is the pre-filled rate a real quote?", "a": "No — it's the lowest representative 30-year rate among the credit unions we review, as a starting point. Get an actual Loan Estimate for your real rate."},
    ]
    url = f"{BASE_URL}/mortgage-calculator/"
    render(
        "mortgagecalc_page.html", "mortgage-calculator/index.html",
        title=f"Mortgage Payment Calculator ({YEAR}) | Credit Union Reviewer",
        meta_description="Free mortgage calculator: estimate your monthly principal and interest and total interest by home price, down payment, term, and rate.",
        depth=1, og_type="article",
        schemas=[article_schema("Mortgage Payment Calculator", "Estimate monthly mortgage payments and total interest.", url),
                 faq_schema(mtg_faqs),
                 breadcrumb_schema([{"name": "Home", "href": ""},
                                    {"name": "Mortgage Calculator", "href": "mortgage-calculator/"}])],
        breadcrumbs=[{"name": "Home", "href": "index.html"},
                     {"name": "Mortgage Calculator", "href": "mortgage-calculator/index.html"}],
        faqs=mtg_faqs,
    )

    # ---------- Full directory (all credit unions) ----------
    url = f"{BASE_URL}/credit-unions/"
    render(
        "directory.html", "credit-unions/index.html",
        title=f"All {len(CUS)} Credit Unions We Review (A–Z Directory) | Credit Union Reviewer",
        meta_description=f"Browse all {len(CUS)} credit unions we review. Search by name and filter by state, membership, and review depth. Every credit union links to its review.",
        depth=1,
        schemas=[breadcrumb_schema([{"name": "Home", "href": ""},
                                    {"name": "Credit Union Directory", "href": "credit-unions/"}])],
        breadcrumbs=[{"name": "Home", "href": "index.html"},
                     {"name": "Directory", "href": "credit-unions/index.html"}],
        all_cus=DIRECTORY, state_names_json=json.dumps(STATE_NAMES, ensure_ascii=False),
    )

    # ---------- 404 ----------
    render(
        "notfound.html", "404.html",
        title="Page Not Found | Credit Union Reviewer",
        meta_description="The page you were looking for could not be found.",
        depth=0,
    )
    PAGES.remove("404.html")  # don't index the 404 in the sitemap

    # ---------- sitemap + robots ----------
    priority = {"": "1.0", "best-credit-unions/": "1.0", "anyone-can-join/": "1.0",
                "credit-union-vs-bank/": "0.9", "how-to-join/": "0.9", "guides/": "0.9",
                "can-i-join/": "0.9", "ncua-insurance/": "0.8", "state/": "0.8"}
    for cat in CATEGORIES:
        priority[cat["slug"] + "/"] = "0.9"
    priority["rates/"] = "0.9"
    priority["compare/"] = "0.8"
    priority["glossary/"] = "0.6"
    priority["cookies/"] = "0.3"
    priority["disclaimer/"] = "0.3"
    priority["auto-loan-calculator/"] = "0.8"
    priority["mortgage-calculator/"] = "0.8"
    priority["credit-unions/"] = "0.9"
    for m in matchups:
        priority["compare/" + m["slug"] + "/"] = "0.7"
    lines = ['<?xml version="1.0" encoding="UTF-8"?>',
             '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for p in sorted(set(PAGES)):
        pr = priority.get(p, "0.8" if p.startswith("reviews/") or p.startswith("state/") else "0.4")
        lines.append(f"  <url><loc>{BASE_URL}/{p}</loc>"
                     f"<lastmod>{VERIFIED_DATE}</lastmod>"
                     f"<priority>{pr}</priority></url>")
    lines.append("</urlset>")
    (DIST / "sitemap.xml").write_text("\n".join(lines))
    (DIST / "robots.txt").write_text(
        f"User-agent: *\nAllow: /\n\nSitemap: {BASE_URL}/sitemap.xml\n")

    # Google AdSense authorized-sellers file (exact line required by AdSense).
    (DIST / "ads.txt").write_text(
        "google.com, pub-4897434778726769, DIRECT, f08c47fec0942fa0\n")

    print(f"Built {len(PAGES)} pages -> {DIST}")


if __name__ == "__main__":
    main()
