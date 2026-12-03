// more_events_data.inc -- WRITTEN BY tools/gen_more_events.py FROM patcher/vf1_more_events.py: do not edit.
// More Events' events, as Custom Events' own structures (custom_events.inc). Every text is marked (TR_N) for
// the patch-strings list and translated where it is shown. Placeholders: {name} {family} and the pronouns
// these events use (gMeWords, at the end).
enum { ME_COUNT = 38, ME_REPLACE_LOW = 30, ME_REPLACE_HIGH = 50 };
static CeEffect gMeX0_0_0[] = { { 1, 10, 10, 0 } };
static CeOutcome gMeO0_0[] = { { 1, -1, 1, (wchar_t *)L"", gMeX0_0_0 }, { 1, -1, 0, (wchar_t *)TR_N(L"(no effect)"), 0 } };
static CeChoice gMeC0[] = { { (wchar_t *)L"", 2, gMeO0_0 } };
static CePage gMeP0[] = { { (wchar_t *)TR_N(L"Subject: Garden Club Newsletter\n\nDear {family} family, this month's newsletter is mostly about tomatoes. Mrs. Pickering's tomatoes, to be exact, which she says are \"the size of a toddler's head.\" We have asked her to stop saying that. Members who weed their yard this week get a free packet of seeds at the meeting."), 1, gMeC0 } };
static CeEffect gMeX1_0_0[] = { { 1, 15, 40, 0 } };
static CeOutcome gMeO1_0[] = { { 1, -1, 1, (wchar_t *)L"", gMeX1_0_0 } };
static CeChoice gMeC1[] = { { (wchar_t *)L"", 1, gMeO1_0 } };
static CePage gMeP1[] = { { (wchar_t *)TR_N(L"Subject: Thank you!!!\n\nDear {family} family, our cat Biscuit was found sleeping in your flower box. She is home now and very proud of herself. Please accept a small thank-you. Biscuit says nothing, because she is a cat."), 1, gMeC1 } };
static CeEffect gMeX2_0_0[] = { { 2, 30, 30, 0 } };
static CeOutcome gMeO2_0[] = { { 1, -1, 1, (wchar_t *)L"", gMeX2_0_0 } };
static CeChoice gMeC2[] = { { (wchar_t *)L"", 1, gMeO2_0 } };
static CePage gMeP2[] = { { (wchar_t *)TR_N(L"Subject: Delivery Mix-Up\n\nDear customer, last night one of our drivers left a large pineapple-and-anchovy pizza at your door by mistake. We are very sorry. We will not ask what happened to it. A coupon is attached."), 1, gMeC2 } };
static CeEffect gMeX3_0_0[] = { { 1, 10, 60, 0 } };
static CeOutcome gMeO3_0[] = { { 1, -1, 1, (wchar_t *)L"", gMeX3_0_0 } };
static CeOutcome gMeO3_1[] = { { 1, -1, 0, (wchar_t *)TR_N(L"(no effect)"), 0 } };
static CeChoice gMeC3[] = { { (wchar_t *)TR_N(L"Sell Some Old Things"), 1, gMeO3_0 }, { (wchar_t *)TR_N(L"Stay Home"), 1, gMeO3_1 } };
static CePage gMeP3[] = { { (wchar_t *)TR_N(L"Subject: Yard Sale Saturday!\n\nNeighbors! Bring your old things and your loose change. Last year somebody sold a lamp shaped like a duck for $40, and we are still talking about it."), 2, gMeC3 } };
static CeEffect gMeX4_0_0[] = { { 4, 5, 0, 1 } };
static CeOutcome gMeO4_0[] = { { 1, -1, 1, (wchar_t *)L"", gMeX4_0_0 } };
static CeChoice gMeC4[] = { { (wchar_t *)L"", 1, gMeO4_0 } };
static CePage gMeP4[] = { { (wchar_t *)TR_N(L"Subject: Book Club, This Thursday\n\nHi {name}! We are reading the one about the lighthouse keeper. Nobody has finished it. Come anyway, there will be cake, and we will mostly talk about the cake."), 1, gMeC4 } };
static CeEffect gMeX5_0_0[] = { { 4, 10, 0, 0 }, { 17, 1, 0, 0 } };
static CeOutcome gMeO5_0[] = { { 1, -1, 2, (wchar_t *)L"", gMeX5_0_0 } };
static CeChoice gMeC5[] = { { (wchar_t *)L"", 1, gMeO5_0 } };
static CePage gMeP5[] = { { (wchar_t *)TR_N(L"Subject: Hello from far away!\n\nDear {name}, my name is Ana and my class picked your town on the map. Do you have a dog? We have three goats. One of them eats socks. Please write back!"), 1, gMeC5 } };
static CeEffect gMeX6_0_0[] = { { 1, 5, 25, 0 } };
static CeOutcome gMeO6_0[] = { { 1, -1, 1, (wchar_t *)L"", gMeX6_0_0 } };
static CeChoice gMeC6[] = { { (wchar_t *)L"", 1, gMeO6_0 } };
static CePage gMeP6[] = { { (wchar_t *)TR_N(L"Subject: Good News from the Library\n\nThis month only, we forgive every late fee! Bring back that book about birds. We know it was you. We are not angry."), 1, gMeC6 } };
static CeEffect gMeX7_0_0[] = { { 2, 50, 50, 0 } };
static CeOutcome gMeO7_0[] = { { 1, -1, 1, (wchar_t *)L"", gMeX7_0_0 } };
static CeChoice gMeC7[] = { { (wchar_t *)L"", 1, gMeO7_0 } };
static CePage gMeP7[] = { { (wchar_t *)TR_N(L"Subject: Oops! Our Mistake\n\nDear shopper, our coupon printer printed \"99% off\" instead of \"9% off.\" We have honoured it for exactly one customer before anyone noticed. That customer was you."), 1, gMeC7 } };
static CeEffect gMeX8_0_0[] = { { 4, 20, 0, 0 } };
static CeEffect gMeX8_0_1[] = { { 4, 10, 0, 1 } };
static CeOutcome gMeO8_0[] = { { 1, -1, 1, (wchar_t *)TR_N(L"a whistling act nobody expected"), gMeX8_0_0 }, { 1, -1, 1, (wchar_t *)L"", gMeX8_0_1 } };
static CeEffect gMeX8_1_0[] = { { 4, -10, 0, 0 } };
static CeOutcome gMeO8_1[] = { { 1, -1, 1, (wchar_t *)L"", gMeX8_1_0 } };
static CeChoice gMeC8[] = { { (wchar_t *)TR_N(L"Go and Cheer"), 2, gMeO8_0 }, { (wchar_t *)TR_N(L"Too Busy Tonight"), 1, gMeO8_1 } };
static CePage gMeP8[] = { { (wchar_t *)TR_N(L"Subject: School Talent Show\n\nDear {family} family, {name} has signed up for the talent show. {He} has not told us what the talent is. {He} only said \"you'll see.\""), 2, gMeC8 } };
static CeEffect gMeX9_0_0[] = { { 2, 20, 20, 0 } };
static CeOutcome gMeO9_0[] = { { 1, -1, 1, (wchar_t *)L"", gMeX9_0_0 } };
static CeChoice gMeC9[] = { { (wchar_t *)L"", 1, gMeO9_0 } };
static CePage gMeP9[] = { { (wchar_t *)TR_N(L"Subject: Grandma Rosa's Soup\n\nDear neighbor, here is the soup recipe you asked about. Do not skip the bay leaf. Grandma Rosa will know."), 1, gMeC9 } };
static CeEffect gMeX10_0_0[] = { { 1, 5, 5, 0 } };
static CeOutcome gMeO10_0[] = { { 1, -1, 1, (wchar_t *)L"", gMeX10_0_0 } };
static CeOutcome gMeO10_1[] = { { 1, -1, 0, (wchar_t *)TR_N(L"(no effect)"), 0 } };
static CeChoice gMeC10[] = { { (wchar_t *)TR_N(L"Give a Fair Answer"), 1, gMeO10_0 }, { (wchar_t *)TR_N(L"Ignore It"), 1, gMeO10_1 } };
static CePage gMeP10[] = { { (wchar_t *)TR_N(L"Subject: Tell Us How We're Doing\n\nPlease rate our service from 1 to 10. Before you answer, please remember that we are the ones with the lights."), 2, gMeC10 } };
static CeEffect gMeX11_0_0[] = { { 6, -20, 0, 0 }, { 4, 15, 0, 0 } };
static CeOutcome gMeO11_0[] = { { 1, -1, 2, (wchar_t *)L"", gMeX11_0_0 } };
static CeOutcome gMeO11_1[] = { { 1, -1, 0, (wchar_t *)TR_N(L"(no effect)"), 0 } };
static CeChoice gMeC11[] = { { (wchar_t *)TR_N(L"Run It"), 1, gMeO11_0 }, { (wchar_t *)TR_N(L"Cheer From the Side"), 1, gMeO11_1 } };
static CePage gMeP11[] = { { (wchar_t *)TR_N(L"Subject: Charity Fun Run\n\n{name}, the town fun run is this weekend. Every runner gets a T-shirt in a colour we are calling \"bold.\""), 2, gMeC11 } };
static CeEffect gMeX12_0_0[] = { { 4, 5, 0, 1 } };
static CeOutcome gMeO12_0[] = { { 1, -1, 1, (wchar_t *)L"", gMeX12_0_0 } };
static CeChoice gMeC12[] = { { (wchar_t *)L"", 1, gMeO12_0 } };
static CePage gMeP12[] = { { (wchar_t *)TR_N(L"Subject: Look What I Found!\n\nHi {name}, I was cleaning the attic and found a photo of us at the lake, the summer you fell out of the canoe twice. I'm framing it. You're welcome."), 1, gMeC12 } };
static CeEffect gMeX13_0_0[] = { { 1, 20, 45, 0 } };
static CeOutcome gMeO13_0[] = { { 1, -1, 1, (wchar_t *)L"", gMeX13_0_0 } };
static CeChoice gMeC13[] = { { (wchar_t *)L"", 1, gMeO13_0 } };
static CePage gMeP13[] = { { (wchar_t *)TR_N(L"Subject: Energy Saver Rebate\n\nYour household used less power this season. Thank you for turning off the lights. (We assume it was you and not a power cut.)"), 1, gMeC13 } };
static CeOutcome gMeO14_0[] = { { 1, -1, 0, (wchar_t *)TR_N(L"(no effect)"), 0 } };
static CeChoice gMeC14[] = { { (wchar_t *)L"", 1, gMeO14_0 } };
static CePage gMeP14[] = { { (wchar_t *)TR_N(L"Subject: Did It Work?\n\nDear {name}, did my hiccup cure work? Hold your breath, drink water upside down, and think about a giraffe. If it did not work, try a different giraffe."), 1, gMeC14 } };
static CeEffect gMeX15_0_0[] = { { 6, -10, 0, 0 }, { 4, 5, 0, 1 } };
static CeOutcome gMeO15_0[] = { { 1, -1, 2, (wchar_t *)L"", gMeX15_0_0 } };
static CeOutcome gMeO15_1[] = { { 1, -1, 0, (wchar_t *)TR_N(L"(no effect)"), 0 } };
static CeChoice gMeC15[] = { { (wchar_t *)TR_N(L"Volunteer"), 1, gMeO15_0 }, { (wchar_t *)TR_N(L"Decline Politely"), 1, gMeO15_1 } };
static CePage gMeP15[] = { { (wchar_t *)TR_N(L"Subject: Judges Needed\n\nWe need one more judge for the school science fair. Last year's winner made a volcano. The year before, also a volcano. Please come and be amazed by a volcano."), 2, gMeC15 } };
static CeEffect gMeX16_0_0[] = { { 16, 1, 0, 0 } };
static CeOutcome gMeO16_0[] = { { 1, -1, 1, (wchar_t *)L"", gMeX16_0_0 } };
static CeChoice gMeC16[] = { { (wchar_t *)L"", 1, gMeO16_0 } };
static CePage gMeP16[] = { { (wchar_t *)TR_N(L"Subject: About the Box\n\nHi, a box for you was left at our house. It was labelled \"fragile\" and also \"this side up\" on every side. We brought it over."), 1, gMeC16 } };
static CeEffect gMeX17_0_0[] = { { 2, -40, -40, 0 }, { 4, 10, 0, 1 } };
static CeOutcome gMeO17_0[] = { { 1, -1, 2, (wchar_t *)L"", gMeX17_0_0 } };
static CeOutcome gMeO17_1[] = { { 1, -1, 0, (wchar_t *)TR_N(L"(no effect)"), 0 } };
static CeChoice gMeC17[] = { { (wchar_t *)TR_N(L"Give Some Food"), 1, gMeO17_0 }, { (wchar_t *)TR_N(L"Not This Time"), 1, gMeO17_1 } };
static CePage gMeP17[] = { { (wchar_t *)TR_N(L"Subject: Holiday Food Drive\n\nThe food bank is collecting for families this winter. Anything you can spare helps."), 2, gMeC17 } };
static CeEffect gMeX18_0_0[] = { { 1, 50, 50, 0 } };
static CeOutcome gMeO18_0[] = { { 1, -1, 1, (wchar_t *)L"", gMeX18_0_0 }, { 1, -1, 0, (wchar_t *)TR_N(L"(no effect)"), 0 } };
static CeChoice gMeC18[] = { { (wchar_t *)L"", 2, gMeO18_0 } };
static CePage gMeP18[] = { { (wchar_t *)TR_N(L"Subject: Tidy Town Award\n\nThe town thanks every household that kept its yard tidy this year. Yours was on the list. The list was short."), 1, gMeC18 } };
static CeOutcome gMeO19_0[] = { { 1, -1, 0, (wchar_t *)TR_N(L"(no effect)"), 0 } };
static CeChoice gMeC19[] = { { (wchar_t *)L"", 1, gMeO19_0 } };
static CePage gMeP19[] = { { (wchar_t *)TR_N(L"Subject: Found: One Glove\n\nSomeone left a single blue glove on our fence. If it's yours, it is waiting there, waving at everybody who walks by."), 1, gMeC19 } };
static CeEffect gMeX20_0_0[] = { { 1, -15, -15, 0 }, { 4, 10, 0, 1 } };
static CeOutcome gMeO20_0[] = { { 1, -1, 2, (wchar_t *)L"", gMeX20_0_0 } };
static CeEffect gMeX20_1_0[] = { { 4, -5, 0, 0 } };
static CeOutcome gMeO20_1[] = { { 1, -1, 1, (wchar_t *)L"", gMeX20_1_0 } };
static CeChoice gMeC20[] = { { (wchar_t *)TR_N(L"Buy Ice Cream for Everyone ($15)"), 1, gMeO20_0 }, { (wchar_t *)TR_N(L"Not Today"), 1, gMeO20_1 } };
static CePage gMeP20[] = { { (wchar_t *)TR_N(L"The ice cream truck is playing its song at the end of the street. {name} is already at the window with both hands pressed to the glass."), 2, gMeC20 } };
static CeEffect gMeX21_0_0[] = { { 4, 15, 0, 0 } };
static CeOutcome gMeO21_0[] = { { 1, -1, 1, (wchar_t *)L"", gMeX21_0_0 } };
static CeChoice gMeC21[] = { { (wchar_t *)L"", 1, gMeO21_0 } };
static CePage gMeP21[] = { { (wchar_t *)TR_N(L"It rained all morning. {name} has found the biggest puddle in the yard and is testing, very scientifically, how high a splash can go."), 1, gMeC21 } };
static CeEffect gMeX22_0_0[] = { { 2, -10, -10, 0 }, { 4, 5, 0, 1 } };
static CeOutcome gMeO22_0[] = { { 1, -1, 2, (wchar_t *)L"", gMeX22_0_0 } };
static CeChoice gMeC22[] = { { (wchar_t *)L"", 1, gMeO22_0 } };
static CePage gMeP22[] = { { (wchar_t *)TR_N(L"A squirrel has carried off a bread roll from the kitchen window. It is now sitting on the fence eating it, and looking at the family as if they owe it butter."), 1, gMeC22 } };
static CeEffect gMeX23_0_0[] = { { 1, 10, 10, 0 } };
static CeOutcome gMeO23_0[] = { { 1, -1, 1, (wchar_t *)L"", gMeX23_0_0 } };
static CeEffect gMeX23_1_0[] = { { 12, 3, 6, 0 } };
static CeOutcome gMeO23_1[] = { { 1, -1, 1, (wchar_t *)L"", gMeX23_1_0 } };
static CeChoice gMeC23[] = { { (wchar_t *)TR_N(L"Help Fix It"), 1, gMeO23_0 }, { (wchar_t *)TR_N(L"Enjoy the Free Watering"), 1, gMeO23_1 } };
static CePage gMeP23[] = { { (wchar_t *)TR_N(L"The neighbors' sprinkler is stuck and is watering your whole yard, the path and the mail carrier."), 2, gMeC23 } };
static CeEffect gMeX24_0_0[] = { { 18, 1, 0, 0 } };
static CeOutcome gMeO24_0[] = { { 1, -1, 1, (wchar_t *)L"", gMeX24_0_0 } };
static CeChoice gMeC24[] = { { (wchar_t *)L"", 1, gMeO24_0 } };
static CePage gMeP24[] = { { (wchar_t *)TR_N(L"Somebody found an old family movie in a box. Everyone gathers to watch, mostly to laugh at the haircuts."), 1, gMeC24 } };
static CeEffect gMeX25_0_0[] = { { 2, 25, 25, 0 } };
static CeOutcome gMeO25_0[] = { { 1, -1, 1, (wchar_t *)L"", gMeX25_0_0 } };
static CeChoice gMeC25[] = { { (wchar_t *)L"", 1, gMeO25_0 } };
static CePage gMeP25[] = { { (wchar_t *)TR_N(L"A neighbor drops off a tray of leftover cookies from the school bake sale. \"We made too many,\" she says, which nobody has ever said about cookies before."), 1, gMeC25 } };
static CeEffect gMeX26_0_0[] = { { 4, 20, 0, 0 }, { 6, -5, 0, 2 } };
static CeOutcome gMeO26_0[] = { { 1, -1, 2, (wchar_t *)L"", gMeX26_0_0 } };
static CeEffect gMeX26_1_0[] = { { 4, -10, 0, 0 } };
static CeOutcome gMeO26_1[] = { { 1, -1, 1, (wchar_t *)L"", gMeX26_1_0 } };
static CeChoice gMeC26[] = { { (wchar_t *)TR_N(L"Let Them Play"), 1, gMeO26_0 }, { (wchar_t *)TR_N(L"Ask Them to Practise Elsewhere"), 1, gMeO26_1 } };
static CePage gMeP26[] = { { (wchar_t *)TR_N(L"{name} and some friends want to practise their band in the garage. They know three songs. Two of them are the same song."), 2, gMeC26 } };
static CeEffect gMeX27_0_0[] = { { 6, -15, 0, 1 }, { 13, 0, 0, 0 } };
static CeOutcome gMeO27_0[] = { { 1, -1, 2, (wchar_t *)L"", gMeX27_0_0 } };
static CeOutcome gMeO27_1[] = { { 1, -1, 0, (wchar_t *)TR_N(L"(no effect)"), 0 } };
static CeChoice gMeC27[] = { { (wchar_t *)TR_N(L"Clean Everything"), 1, gMeO27_0 }, { (wchar_t *)TR_N(L"Maybe Next Weekend"), 1, gMeO27_1 } };
static CePage gMeP27[] = { { (wchar_t *)TR_N(L"The sun is out and the windows are open. It feels like the right day to clean the whole house."), 2, gMeC27 } };
static CeEffect gMeX28_0_0[] = { { 4, 10, 0, 1 } };
static CeOutcome gMeO28_0[] = { { 1, -1, 1, (wchar_t *)L"", gMeX28_0_0 } };
static CeChoice gMeC28[] = { { (wchar_t *)L"", 1, gMeO28_0 } };
static CePage gMeP28[] = { { (wchar_t *)TR_N(L"A small puppy follows {name} all the way home and sits on the doorstep, wagging. After a long, happy afternoon, the owner arrives, very relieved, and takes the puppy home."), 1, gMeC28 } };
static CeEffect gMeX29_0_0[] = { { 6, 30, 0, 0 } };
static CeOutcome gMeO29_0[] = { { 1, -1, 1, (wchar_t *)L"", gMeX29_0_0 } };
static CeChoice gMeC29[] = { { (wchar_t *)L"", 1, gMeO29_0 } };
static CePage gMeP29[] = { { (wchar_t *)TR_N(L"{name} sits down \"just for a minute\" and wakes up an hour later with a cushion pattern on {his} face."), 1, gMeC29 } };
static CeEffect gMeX30_0_0[] = { { 2, -5, -5, 0 }, { 1, 5, 30, 0 }, { 4, 15, 0, 0 } };
static CeOutcome gMeO30_0[] = { { 1, -1, 3, (wchar_t *)L"", gMeX30_0_0 } };
static CeEffect gMeX30_1_0[] = { { 4, -5, 0, 0 } };
static CeOutcome gMeO30_1[] = { { 1, -1, 1, (wchar_t *)L"", gMeX30_1_0 } };
static CeChoice gMeC30[] = { { (wchar_t *)TR_N(L"Help Set It Up"), 1, gMeO30_0 }, { (wchar_t *)TR_N(L"Maybe Another Day"), 1, gMeO30_1 } };
static CePage gMeP30[] = { { (wchar_t *)TR_N(L"{name} wants to set up a lemonade stand in front of the house. {He} has already made a sign. It says \"LEMMONADE.\""), 2, gMeC30 } };
static CeEffect gMeX31_0_0[] = { { 18, 2, 0, 0 }, { 4, 5, 0, 1 } };
static CeOutcome gMeO31_0[] = { { 1, -1, 2, (wchar_t *)L"", gMeX31_0_0 } };
static CeChoice gMeC31[] = { { (wchar_t *)L"", 1, gMeO31_0 } };
static CePage gMeP31[] = { { (wchar_t *)TR_N(L"The yard is full of fireflies tonight. Everyone goes outside to watch them blink on and off over the grass."), 1, gMeC31 } };
static CeEffect gMeX32_0_0[] = { { 2, -10, -10, 0 } };
static CeOutcome gMeO32_0[] = { { 1, -1, 1, (wchar_t *)L"", gMeX32_0_0 } };
static CeChoice gMeC32[] = { { (wchar_t *)L"", 1, gMeO32_0 } };
static CePage gMeP32[] = { { (wchar_t *)TR_N(L"On the way in, the bottom of the grocery bag gives out. Oranges roll down the whole street. A few neighbors help chase them. One orange is never seen again."), 1, gMeC32 } };
static CeEffect gMeX33_0_0[] = { { 2, -5, -5, 0 } };
static CeEffect gMeX33_0_1[] = { { 15, 0, 0, 0 } };
static CeOutcome gMeO33_0[] = { { 1, -1, 1, (wchar_t *)TR_N(L"a forgotten sandwich behind the fridge"), gMeX33_0_0 }, { 1, -1, 1, (wchar_t *)TR_N(L"it was coming from outside"), gMeX33_0_1 } };
static CeEffect gMeX33_1_1[] = { { 8, 2, 0, 0 } };
static CeOutcome gMeO33_1[] = { { 1, -1, 0, (wchar_t *)TR_N(L"the smell goes away\n\n(no effect)"), 0 }, { 1, -1, 1, (wchar_t *)L"", gMeX33_1_1 } };
static CeChoice gMeC33[] = { { (wchar_t *)TR_N(L"Search the Kitchen"), 2, gMeO33_0 }, { (wchar_t *)TR_N(L"Open a Window and Hope"), 2, gMeO33_1 } };
static CePage gMeP33[] = { { (wchar_t *)TR_N(L"There is a strange smell in the kitchen. Nobody knows what it is. Everyone has a theory. The dog, if there is one, has an alibi."), 2, gMeC33 } };
static CeEffect gMeX34_0_0[] = { { 8, 6, 0, 0 } };
static CeOutcome gMeO34_0[] = { { 1, -1, 1, (wchar_t *)L"", gMeX34_0_0 } };
static CeChoice gMeC34[] = { { (wchar_t *)L"", 1, gMeO34_0 } };
static CePage gMeP34[] = { { (wchar_t *)TR_N(L"The trees on the street are all blooming at once. Everything is covered in yellow dust, including the cat."), 1, gMeC34 } };
static CeEffect gMeX35_0_0[] = { { 4, 10, 0, 1 } };
static CeOutcome gMeO35_0[] = { { 1, -1, 1, (wchar_t *)L"", gMeX35_0_0 } };
static CeChoice gMeC35[] = { { (wchar_t *)L"", 1, gMeO35_0 } };
static CePage gMeP35[] = { { (wchar_t *)TR_N(L"Someone dusts off an old board game. Nobody remembers the rules, so everyone makes up their own. Nobody wins. It is the best night in weeks."), 1, gMeC35 } };
static CeEffect gMeX36_0_0[] = { { 1, 1, 1, 0 }, { 4, 15, 0, 0 } };
static CeOutcome gMeO36_0[] = { { 1, -1, 2, (wchar_t *)L"", gMeX36_0_0 } };
static CeChoice gMeC36[] = { { (wchar_t *)L"", 1, gMeO36_0 } };
static CePage gMeP36[] = { { (wchar_t *)TR_N(L"{name} has lost a tooth and is showing everybody the gap. By morning there is a coin under the pillow and a very small thank-you note."), 1, gMeC36 } };
static CeEffect gMeX37_0_0[] = { { 4, 10, 0, 0 } };
static CeEffect gMeX37_0_1[] = { { 4, -5, 0, 0 } };
static CeOutcome gMeO37_0[] = { { 7, -1, 1, (wchar_t *)TR_N(L"the door stops squeaking"), gMeX37_0_0 }, { 3, -1, 1, (wchar_t *)TR_N(L"it squeaks louder"), gMeX37_0_1 } };
static CeEffect gMeX37_1_0[] = { { 1, -20, -20, 0 } };
static CeOutcome gMeO37_1[] = { { 1, -1, 1, (wchar_t *)L"", gMeX37_1_0 } };
static CeChoice gMeC37[] = { { (wchar_t *)TR_N(L"Let {Him} Try"), 2, gMeO37_0 }, { (wchar_t *)TR_N(L"Call Somebody ($20)"), 1, gMeO37_1 } };
static CePage gMeP37[] = { { (wchar_t *)TR_N(L"{name} has decided to fix the squeaky door by {himself}. {He} has watched one video about it and owns one screwdriver."), 2, gMeC37 } };
// title, kind (1 Email Event, 2 Popup Event), the person's age [low, high) in age units (-1: none),
// needs (bit k: NEEDS k), the event's own filters, each outcome's filters and If: (in choice order),
// its content note, its page.
static const MeInfo gMoreEvents[ME_COUNT] = {
    { TR_N(L"The Garden Club Newsletter"), 1, -1, -1, 0x0u, 0x00000000u, { 0x00000000u, 0x00000000u }, { 1, 2 }, 0, gMeP0 },   // E01
    { TR_N(L"Lost Cat Found"), 1, -1, -1, 0x0u, 0x00000000u, { 0x00000000u }, { 0 }, 0, gMeP1 },   // E02
    { TR_N(L"The Wrong Pizza"), 1, -1, -1, 0x0u, 0x00000000u, { 0x00000000u }, { 0 }, 0, gMeP2 },   // E03
    { TR_N(L"Neighborhood Yard Sale"), 1, -1, -1, 0x0u, 0x00000000u, { 0x00000000u, 0x00000000u }, { 0, 0 }, 0, gMeP3 },   // E04
    { TR_N(L"The Book Club"), 1, 380, -1, 0x0u, 0x00000000u, { 0x00000000u }, { 0 }, 0, gMeP4 },   // E05
    { TR_N(L"Pen Pal"), 1, -1, 380, 0x0u, 0x00000000u, { 0x00000000u }, { 0 }, 0, gMeP5 },   // E06
    { TR_N(L"Library Late Fee Amnesty"), 1, -1, -1, 0x0u, 0x00000000u, { 0x00000000u }, { 0 }, 0, gMeP6 },   // E07
    { TR_N(L"Coupon Mix-Up"), 1, -1, -1, 0x0u, 0x00000000u, { 0x00000000u }, { 0 }, 0, gMeP7 },   // E08
    { TR_N(L"The Talent Show"), 1, 100, 280, 0x0u, 0x00000000u, { 0x00000000u, 0x00000000u, 0x00000000u }, { 0, 0, 0 }, 0, gMeP8 },   // E09
    { TR_N(L"Recipe Swap"), 1, -1, -1, 0x0u, 0x00000000u, { 0x00000000u }, { 0 }, 0, gMeP9 },   // E10
    { TR_N(L"Power Company Survey"), 1, -1, -1, 0x0u, 0x00000000u, { 0x00000000u, 0x00000000u }, { 0, 0 }, 0, gMeP10 },   // E11
    { TR_N(L"The Marathon"), 1, 380, -1, 0x0u, 0x00000000u, { 0x00000000u, 0x00000000u }, { 0, 0 }, 0, gMeP11 },   // E12
    { TR_N(L"Old Photo Found"), 1, 380, -1, 0x0u, 0x00000000u, { 0x00000000u }, { 0 }, 0, gMeP12 },   // E13
    { TR_N(L"Utility Rebate"), 1, -1, -1, 0x0u, 0x00000000u, { 0x00000000u }, { 0 }, 0, gMeP13 },   // E14
    { TR_N(L"The Hiccup Cure"), 1, -1, -1, 0x0u, 0x00000000u, { 0x00000000u }, { 0 }, 0, gMeP14 },   // E15
    { TR_N(L"Science Fair Volunteer"), 1, 380, -1, 0x0u, 0x00000000u, { 0x00000000u, 0x00000000u }, { 0, 0 }, 0, gMeP15 },   // E16
    { TR_N(L"Wrong Address Package"), 1, -1, -1, 0x0u, 0x00000000u, { 0x00000000u }, { 0 }, 0, gMeP16 },   // E17
    { TR_N(L"Thank You From the Food Bank"), 1, -1, -1, 0x0u, 0x00000000u, { 0x00000000u, 0x00000000u }, { 0, 0 }, 0, gMeP17 },   // E18
    { TR_N(L"A Letter From the Mayor"), 1, -1, -1, 0x0u, 0x00000000u, { 0x00000000u, 0x00000000u }, { 3, 4 }, 0, gMeP18 },   // E19
    { TR_N(L"Lost Glove"), 1, -1, -1, 0x0u, 0x00000000u, { 0x00000000u }, { 0 }, 0, gMeP19 },   // E20
    { TR_N(L"The Ice Cream Truck"), 2, -1, 280, 0x0u, 0x00000000u, { 0x00000000u, 0x00000000u }, { 0, 0 }, 0, gMeP20 },   // P01
    { TR_N(L"Rainy Day Puddles"), 2, -1, 280, 0x0u, 0x00000000u, { 0x00000000u }, { 0 }, 0, gMeP21 },   // P02
    { TR_N(L"The Squirrel Thief"), 2, -1, -1, 0x0u, 0x00000000u, { 0x00000000u }, { 0 }, 0, gMeP22 },   // P03
    { TR_N(L"The Broken Sprinkler"), 2, -1, -1, 0x0u, 0x00000000u, { 0x00000000u, 0x00000000u }, { 0, 0 }, 0, gMeP23 },   // P04
    { TR_N(L"Movie Night"), 2, -1, -1, 0x2u, 0x00000000u, { 0x00000000u }, { 0 }, 0, gMeP24 },   // P05
    { TR_N(L"Surprise Bake Sale Leftovers"), 2, -1, -1, 0x0u, 0x00000000u, { 0x00000000u }, { 0 }, 0, gMeP25 },   // P06
    { TR_N(L"The Garage Band"), 2, 280, 380, 0x0u, 0x00000000u, { 0x00000000u, 0x00000000u }, { 0, 0 }, 0, gMeP26 },   // P07
    { TR_N(L"Spring Cleaning"), 2, -1, -1, 0x0u, 0x00000000u, { 0x00000000u, 0x00000000u }, { 0, 0 }, 0, gMeP27 },   // P08
    { TR_N(L"A Stray Puppy"), 2, -1, -1, 0x0u, 0x00000000u, { 0x00000000u }, { 0 }, 0, gMeP28 },   // P09
    { TR_N(L"Power Nap"), 2, 380, -1, 0x0u, 0x00000000u, { 0x00000000u }, { 0 }, 0, gMeP29 },   // P10
    { TR_N(L"The Lemonade Stand"), 2, 120, 280, 0x0u, 0x00000000u, { 0x00000000u, 0x00000000u }, { 0, 0 }, 0, gMeP30 },   // P11
    { TR_N(L"Fireflies"), 2, -1, -1, 0x4u, 0x00000000u, { 0x00000000u }, { 0 }, 0, gMeP31 },   // P12
    { TR_N(L"The Dropped Groceries"), 2, 380, -1, 0x0u, 0x00000000u, { 0x00000000u }, { 0 }, 0, gMeP32 },   // P13
    { TR_N(L"The Mystery Smell"), 2, -1, -1, 0x0u, 0x00000000u, { 0x00000000u, 0x00000000u, 0x00000000u, 0x00000080u }, { 0, 0, 0, 0 }, 0, gMeP33 },   // P14
    { TR_N(L"Pollen Day"), 2, -1, -1, 0x0u, 0x00000000u, { 0x00000080u }, { 0 }, 0, gMeP34 },   // P15
    { TR_N(L"The Board Game Night"), 2, -1, -1, 0x8u, 0x00000000u, { 0x00000000u }, { 0 }, 0, gMeP35 },   // P18
    { TR_N(L"Lost Tooth"), 2, 100, 220, 0x0u, 0x00000000u, { 0x00000000u }, { 0 }, 0, gMeP36 },   // P19
    { TR_N(L"Fix-It Afternoon"), 2, 380, -1, 0x0u, 0x00000000u, { 0x00000000u, 0x00000000u, 0x00000000u }, { 0, 0, 0 }, 0, gMeP37 },   // P20
};
// The pronouns these events use (MeToken): the man's word and the woman's, each translated where it is
// put in. Only the ones used, so every word here is shown; the list ends with an empty row.
static const MeWord gMeWords[] = {
    { L"{He}", TR_N(L"He"), TR_N(L"She") },
    { L"{his}", TR_N(L"his"), TR_N(L"her") },
    { L"{Him}", TR_N(L"Him"), TR_N(L"Her") },
    { L"{himself}", TR_N(L"himself"), TR_N(L"herself") },
    { 0, 0, 0 },
};
