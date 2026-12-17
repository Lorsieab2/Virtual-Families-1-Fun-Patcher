// more_events_data.inc -- WRITTEN BY tools/gen_more_events.py FROM patcher/vf1_more_events.py: do not edit.
// More Events' events, as Custom Events' own structures (custom_events.inc). Every text is marked (TR_N) for
// the patch-strings list and translated where it is shown. Placeholders: {name} {family} {spouse} {chosen} and the
// pronouns these events use (gMeWords, at the end).
enum { ME_COUNT = 93, ME_REPLACE_DEFAULT = 30 };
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
static CePage gMeP7[] = { { (wchar_t *)TR_N(L"Subject: Oops! Our Mistake\n\nDear shopper, our coupon printer printed \"99% off\" instead of \"9% off.\" We have honored it for exactly one customer before anyone noticed. That customer was you."), 1, gMeC7 } };
static CeEffect gMeX8_0_0[] = { { 4, 20, 0, 0 } };
static CeEffect gMeX8_0_1[] = { { 4, 10, 0, 1 } };
static CeOutcome gMeO8_0[] = { { 1, -1, 1, (wchar_t *)TR_N(L"A whistling act nobody expected."), gMeX8_0_0 }, { 1, -1, 1, (wchar_t *)L"", gMeX8_0_1 } };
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
static CePage gMeP11[] = { { (wchar_t *)TR_N(L"Subject: Charity Fun Run\n\n{name}, the town fun run is this weekend. Every runner gets a T-shirt in a color we are calling \"bold.\""), 2, gMeC11 } };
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
static CePage gMeP16[] = { { (wchar_t *)TR_N(L"Subject: About the Box\n\nHi, a box for you was left at our house. It was labeled \"fragile\" and also \"this side up\" on every side. We brought it over."), 1, gMeC16 } };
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
static CeChoice gMeC26[] = { { (wchar_t *)TR_N(L"Let Them Play"), 1, gMeO26_0 }, { (wchar_t *)TR_N(L"Ask Them to Practice Elsewhere"), 1, gMeO26_1 } };
static CePage gMeP26[] = { { (wchar_t *)TR_N(L"{name} and some friends want to practice their band in the garage. They know three songs. Two of them are the same song."), 2, gMeC26 } };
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
static CeOutcome gMeO33_0[] = { { 1, -1, 1, (wchar_t *)TR_N(L"A forgotten sandwich behind the fridge."), gMeX33_0_0 }, { 1, -1, 1, (wchar_t *)TR_N(L"It was coming from outside."), gMeX33_0_1 } };
static CeEffect gMeX33_1_1[] = { { 8, 2, 0, 0 } };
static CeOutcome gMeO33_1[] = { { 1, -1, 0, (wchar_t *)TR_N(L"The smell goes away.\n\n(no effect)"), 0 }, { 1, -1, 1, (wchar_t *)L"", gMeX33_1_1 } };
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
static CeOutcome gMeO37_0[] = { { 7, -1, 1, (wchar_t *)TR_N(L"The door stops squeaking."), gMeX37_0_0 }, { 3, -1, 1, (wchar_t *)TR_N(L"It squeaks louder."), gMeX37_0_1 } };
static CeEffect gMeX37_1_0[] = { { 1, -20, -20, 0 } };
static CeOutcome gMeO37_1[] = { { 1, -1, 1, (wchar_t *)L"", gMeX37_1_0 } };
static CeChoice gMeC37[] = { { (wchar_t *)TR_N(L"Let {Him} Try"), 2, gMeO37_0 }, { (wchar_t *)TR_N(L"Call Somebody ($20)"), 1, gMeO37_1 } };
static CePage gMeP37[] = { { (wchar_t *)TR_N(L"{name} has decided to fix the squeaky door by {himself}. {He} has watched one video about it and owns one screwdriver."), 2, gMeC37 } };
static CeEffect gMeX38_0_0[] = { { 4, 10, 0, 1 }, { 2, -10, -10, 0 } };
static CeOutcome gMeO38_0[] = { { 1, -1, 2, (wchar_t *)L"", gMeX38_0_0 } };
static CeChoice gMeC38[] = { { (wchar_t *)L"", 1, gMeO38_0 } };
static CePage gMeP38[] = { { (wchar_t *)TR_N(L"{name} got up early and made pancakes for everyone. Some were round. Most were shaped like states nobody could name. The family voted the lumpiest one \"the best pancake ever made,\" and {name} has not stopped smiling."), 1, gMeC38 } };
static CeEffect gMeX39_0_0[] = { { 4, 15, 0, 0 }, { 4, 5, 0, 1 } };
static CeOutcome gMeO39_0[] = { { 1, -1, 2, (wchar_t *)L"", gMeX39_0_0 } };
static CeEffect gMeX39_1_0[] = { { 4, -5, 0, 0 } };
static CeOutcome gMeO39_1[] = { { 1, -1, 1, (wchar_t *)L"", gMeX39_1_0 } };
static CeChoice gMeC39[] = { { (wchar_t *)TR_N(L"Pay the Hug"), 1, gMeO39_0 }, { (wchar_t *)TR_N(L"Ask for a Tour Later"), 1, gMeO39_1 } };
static CePage gMeP39[] = { { (wchar_t *)TR_N(L"{name} built a blanket fort in the living room out of every pillow in the house. Admission is one hug. The line goes all the way to the kitchen."), 2, gMeC39 } };
static CeEffect gMeX40_0_0[] = { { 4, 10, 0, 1 }, { 6, 5, 0, 1 } };
static CeOutcome gMeO40_0[] = { { 1, -1, 2, (wchar_t *)L"", gMeX40_0_0 } };
static CeChoice gMeC40[] = { { (wchar_t *)L"", 1, gMeO40_0 } };
static CePage gMeP40[] = { { (wchar_t *)TR_N(L"The family lay out in the yard and looked at the stars. {name} found the Big Dipper, then a \"Medium Dipper,\" then a constellation {he} named after the family dog the {family}s don't have yet."), 1, gMeC40 } };
static CeEffect gMeX41_0_0[] = { { 4, 10, 0, 1 } };
static CeOutcome gMeO41_0[] = { { 1, -1, 1, (wchar_t *)L"", gMeX41_0_0 } };
static CeChoice gMeC41[] = { { (wchar_t *)L"", 1, gMeO41_0 } };
static CePage gMeP41[] = { { (wchar_t *)TR_N(L"Time for the yearly family photo. It took eleven tries. In one, everyone is blinking. In another, {name} is sneezing. The one that goes on the fridge is the one where everybody is laughing."), 1, gMeC41 } };
static CeEffect gMeX42_0_0[] = { { 2, 20, 20, 0 }, { 4, 5, 0, 1 } };
static CeOutcome gMeO42_0[] = { { 1, -1, 2, (wchar_t *)L"", gMeX42_0_0 } };
static CeChoice gMeC42[] = { { (wchar_t *)L"", 1, gMeO42_0 } };
static CePage gMeP42[] = { { (wchar_t *)TR_N(L"While cleaning a drawer, {name} found Grandma's old recipe card for apple pie, in her curly handwriting, with a note in the corner: \"more cinnamon than you think.\" {name} baked it that night. It wasn't quite the same. It was close enough to make everyone quiet for a minute, and then ask for seconds."), 1, gMeC42 } };
static CeEffect gMeX43_0_0[] = { { 4, 10, 0, 1 }, { 6, -5, 0, 1 } };
static CeOutcome gMeO43_0[] = { { 1, -1, 2, (wchar_t *)L"", gMeX43_0_0 } };
static CeChoice gMeC43[] = { { (wchar_t *)L"", 1, gMeO43_0 } };
static CePage gMeP43[] = { { (wchar_t *)TR_N(L"A good song came on the radio while {name} was doing the dishes. The dishes did not get finished. Nobody minded."), 1, gMeC43 } };
static CeEffect gMeX44_0_0[] = { { 4, 15, 0, 0 } };
static CeOutcome gMeO44_0[] = { { 1, -1, 1, (wchar_t *)L"", gMeX44_0_0 } };
static CeChoice gMeC44[] = { { (wchar_t *)L"", 1, gMeO44_0 } };
static CePage gMeP44[] = { { (wchar_t *)TR_N(L"Subject: (scanned from the fridge)\n\n{name}, this is a card your child made you at school. The teacher asked us to send a copy \"for safekeeping.\" It says: \"YOU ARE THE BEST AT EVERYTHING EXCEPT SINGING.\" There is a drawing of you. You are taller than the house."), 1, gMeC44 } };
static CeEffect gMeX45_0_0[] = { { 1, -1, -1, 0 }, { 4, 15, 0, 0 } };
static CeOutcome gMeO45_0[] = { { 1, -1, 2, (wchar_t *)L"", gMeX45_0_0 } };
static CeEffect gMeX45_1_0[] = { { 4, 10, 0, 0 } };
static CeOutcome gMeO45_1[] = { { 1, -1, 1, (wchar_t *)L"", gMeX45_1_0 } };
static CeChoice gMeC45[] = { { (wchar_t *)TR_N(L"Leave a Dollar Under the Pillow"), 1, gMeO45_0 }, { (wchar_t *)TR_N(L"Leave a Shiny Coin"), 1, gMeO45_1 } };
static CePage gMeP45[] = { { (wchar_t *)TR_N(L"{name} lost {his} first tooth! {He} has shown it to every member of the family, twice, and has asked what the going rate is these days."), 2, gMeC45 } };
static CeEffect gMeX46_0_0[] = { { 4, 20, 0, 0 }, { 6, -10, 0, 0 } };
static CeOutcome gMeO46_0[] = { { 1, -1, 2, (wchar_t *)L"", gMeX46_0_0 } };
static CeChoice gMeC46[] = { { (wchar_t *)L"", 1, gMeO46_0 } };
static CePage gMeP46[] = { { (wchar_t *)TR_N(L"{name} rode a bike all the way to the end of the street without anyone holding on. {He} didn't know nobody was holding on until {he} turned around. Then {he} fell over. Then {he} got right back on."), 1, gMeC46 } };
static CeEffect gMeX47_0_0[] = { { 4, 10, 0, 0 }, { 4, 5, 0, 1 } };
static CeOutcome gMeO47_0[] = { { 1, -1, 2, (wchar_t *)L"", gMeX47_0_0 } };
static CeChoice gMeC47[] = { { (wchar_t *)L"", 1, gMeO47_0 } };
static CePage gMeP47[] = { { (wchar_t *)TR_N(L"First day of school. {name} marched in without looking back, which was wonderful, and also a little hard to watch. The family waved anyway. {name} waved back from the window at the very last second."), 1, gMeC47 } };
static CeEffect gMeX48_0_0[] = { { 4, 20, 0, 0 }, { 2, -15, -15, 0 } };
static CeOutcome gMeO48_0[] = { { 1, -1, 2, (wchar_t *)L"", gMeX48_0_0 } };
static CeChoice gMeC48[] = { { (wchar_t *)L"", 1, gMeO48_0 } };
static CePage gMeP48[] = { { (wchar_t *)TR_N(L"{name} turned sixteen this week. The cake had sixteen candles and one \"for luck,\" and it took three breaths to blow them all out. {name} says {he} feels \"basically the same.\" {He} is standing a little taller."), 1, gMeC48 } };
static CeEffect gMeX49_0_0[] = { { 4, 25, 0, 0 } };
static CeEffect gMeX49_0_1[] = { { 4, -5, 0, 0 } };
static CeOutcome gMeO49_0[] = { { 3, -1, 1, (wchar_t *)TR_N(L"Passed!"), gMeX49_0_0 }, { 1, -1, 1, (wchar_t *)TR_N(L"Not this time, but the examiner said \"very close.\""), gMeX49_0_1 } };
static CeChoice gMeC49[] = { { (wchar_t *)L"", 2, gMeO49_0 } };
static CePage gMeP49[] = { { (wchar_t *)TR_N(L"Subject: Driving Test Results\n\nDear {name}, thank you for taking your driving test today. The examiner has asked us to pass on that you signaled at every turn, and also at two places where there was no turn."), 1, gMeC49 } };
static CeEffect gMeX50_0_0[] = { { 4, 20, 0, 0 }, { 4, 10, 0, 1 } };
static CeOutcome gMeO50_0[] = { { 1, -1, 2, (wchar_t *)L"", gMeX50_0_0 } };
static CeChoice gMeC50[] = { { (wchar_t *)L"", 1, gMeO50_0 } };
static CePage gMeP50[] = { { (wchar_t *)TR_N(L"{name} graduated! {His} name was read out, a little wrong, and the family cheered anyway, loud enough that the people in front turned around. Afterward {name} said {he} can't believe it's over. Neither can anyone else."), 1, gMeC50 } };
static CeEffect gMeX51_0_0[] = { { 2, -15, -15, 0 }, { 4, 10, 0, 1 } };
static CeOutcome gMeO51_0[] = { { 1, -1, 2, (wchar_t *)L"", gMeX51_0_0 } };
static CeChoice gMeC51[] = { { (wchar_t *)L"", 1, gMeO51_0 } };
static CePage gMeP51[] = { { (wchar_t *)TR_N(L"{name} has started talking about \"someday getting my own place.\" Someday is far away. Still, the family made {his} favorite dinner tonight, just because."), 1, gMeC51 } };
static CeEffect gMeX52_0_0[] = { { 1, -40, -40, 0 }, { 4, 20, 0, 1 } };
static CeOutcome gMeO52_0[] = { { 1, -1, 2, (wchar_t *)L"", gMeX52_0_0 } };
static CeEffect gMeX52_1_0[] = { { 2, -25, -25, 0 }, { 4, 15, 0, 1 } };
static CeOutcome gMeO52_1[] = { { 1, -1, 2, (wchar_t *)L"", gMeX52_1_0 } };
static CeChoice gMeC52[] = { { (wchar_t *)TR_N(L"Go Out to Dinner"), 1, gMeO52_0 }, { (wchar_t *)TR_N(L"Cook Something Special at Home"), 1, gMeO52_1 } };
static CePage gMeP52[] = { { (wchar_t *)TR_N(L"It's an anniversary! {name} found the old photo album, and the family spent the evening laughing at the haircuts. Some of the haircuts were {name}'s."), 2, gMeC52 } };
static CeEffect gMeX53_0_0[] = { { 4, 5, 0, 0 }, { 4, 5, 0, 1 } };
static CeOutcome gMeO53_0[] = { { 1, -1, 2, (wchar_t *)L"", gMeX53_0_0 } };
static CeChoice gMeC53[] = { { (wchar_t *)L"", 1, gMeO53_0 } };
static CePage gMeP53[] = { { (wchar_t *)TR_N(L"{name} packed up {his} old stuffed animals for younger kids at the shelter. All except one, the one with one ear, who \"just stays.\""), 1, gMeC53 } };
static CeEffect gMeX54_0_0[] = { { 4, 20, 0, 0 } };
static CeEffect gMeX54_0_1[] = { { 4, 10, 0, 0 } };
static CeOutcome gMeO54_0[] = { { 2, -1, 1, (wchar_t *)TR_N(L"Straight A's!"), gMeX54_0_0 }, { 2, -1, 1, (wchar_t *)TR_N(L"Good grades, and a big jump in math."), gMeX54_0_1 } };
static CeChoice gMeC54[] = { { (wchar_t *)L"", 2, gMeO54_0 } };
static CePage gMeP54[] = { { (wchar_t *)TR_N(L"Subject: Report Card\n\nDear {family} family, {name}'s report card is attached. The teacher's note says: \"a joy to have in class, asks excellent questions, sometimes several at once.\""), 1, gMeC54 } };
static CeEffect gMeX55_0_0[] = { { 4, 25, 0, 0 }, { 4, 5, 0, 1 } };
static CeEffect gMeX55_0_1[] = { { 4, 10, 0, 0 } };
static CeOutcome gMeO55_0[] = { { 1, -1, 2, (wchar_t *)TR_N(L"Spelled it right and won!"), gMeX55_0_0 }, { 1, -1, 1, (wchar_t *)TR_N(L"Second place, and a very shiny ribbon."), gMeX55_0_1 } };
static CeChoice gMeC55[] = { { (wchar_t *)L"", 2, gMeO55_0 } };
static CePage gMeP55[] = { { (wchar_t *)TR_N(L"{name} made it to the final round of the school spelling bee. The last word was \"rhythm.\""), 1, gMeC55 } };
static CeEffect gMeX56_0_0[] = { { 4, 20, 0, 0 } };
static CeOutcome gMeO56_0[] = { { 1, -1, 1, (wchar_t *)L"", gMeX56_0_0 } };
static CeChoice gMeC56[] = { { (wchar_t *)L"", 1, gMeO56_0 } };
static CePage gMeP56[] = { { (wchar_t *)TR_N(L"Subject: Science Fair Results\n\nCongratulations! {name}'s project, \"Which Snack Do Ants Like Best?\", won a ribbon. The judges were impressed by the research. The ants were impressed by the snacks. It was, for once, not a volcano."), 1, gMeC56 } };
static CeEffect gMeX57_0_0[] = { { 4, 20, 0, 0 }, { 4, 10, 0, 1 } };
static CeEffect gMeX57_0_1[] = { { 4, 5, 0, 1 }, { 1, -10, -10, 0 } };
static CeOutcome gMeO57_0[] = { { 1, -1, 2, (wchar_t *)TR_N(L"They won!"), gMeX57_0_0 }, { 1, -1, 2, (wchar_t *)TR_N(L"They lost by one point, and went out for ice cream anyway."), gMeX57_0_1 } };
static CeChoice gMeC57[] = { { (wchar_t *)L"", 2, gMeO57_0 } };
static CePage gMeP57[] = { { (wchar_t *)TR_N(L"{name}'s team played in the big game today. The whole family came and brought a sign. The sign had a typo."), 1, gMeC57 } };
static CeEffect gMeX58_0_0[] = { { 4, 15, 0, 0 }, { 4, 5, 0, 1 } };
static CeOutcome gMeO58_0[] = { { 1, -1, 2, (wchar_t *)L"", gMeX58_0_0 } };
static CeChoice gMeC58[] = { { (wchar_t *)L"", 1, gMeO58_0 } };
static CePage gMeP58[] = { { (wchar_t *)TR_N(L"{name} played \"Tree Number Three\" in the school play. {He} had no lines. {He} swayed with more feeling than any tree has ever swayed. The family gave a standing ovation, which was confusing, because it was during the first act."), 1, gMeC58 } };
static CeEffect gMeX59_0_0[] = { { 4, 20, 0, 0 } };
static CeOutcome gMeO59_0[] = { { 1, -1, 1, (wchar_t *)L"", gMeX59_0_0 } };
static CeChoice gMeC59[] = { { (wchar_t *)L"", 1, gMeO59_0 } };
static CePage gMeP59[] = { { (wchar_t *)TR_N(L"Subject: Honor Roll\n\nDear {family} family, we're proud to tell you that {name} made the honor roll. {His} favorite teacher, Mr. Alvarez, is retiring at the end of the year, and he asked us to say this was \"the best way to send me off.\""), 1, gMeC59 } };
static CeEffect gMeX60_0_0[] = { { 1, 50, 50, 0 }, { 4, 15, 0, 0 } };
static CeOutcome gMeO60_0[] = { { 1, -1, 2, (wchar_t *)L"", gMeX60_0_0 } };
static CeChoice gMeC60[] = { { (wchar_t *)L"", 1, gMeO60_0 } };
static CePage gMeP60[] = { { (wchar_t *)TR_N(L"Subject: Employee of the Month!\n\nCongratulations, {name}! You are this month's Employee of the Month. Your photo is now on the wall by the break room, next to the sign about cleaning the microwave."), 1, gMeC60 } };
static CeEffect gMeX61_0_0[] = { { 4, 15, 0, 0 }, { 1, 25, 25, 0 } };
static CeEffect gMeX61_0_1[] = { { 10, 0, 0, 0 }, { 4, 20, 0, 0 } };
static CeOutcome gMeO61_0[] = { { 2, -1, 2, (wchar_t *)TR_N(L"The presentation went great."), gMeX61_0_0 }, { 1, -1, 2, (wchar_t *)TR_N(L"The boss loved it so much there's talk of a promotion."), gMeX61_0_1 } };
static CeEffect gMeX61_1_0[] = { { 6, 15, 0, 0 } };
static CeOutcome gMeO61_1[] = { { 1, -1, 1, (wchar_t *)L"", gMeX61_1_0 } };
static CeChoice gMeC61[] = { { (wchar_t *)TR_N(L"Cheer {Him} On"), 2, gMeO61_0 }, { (wchar_t *)TR_N(L"Let {Him} Rest Instead"), 1, gMeO61_1 } };
static CePage gMeP61[] = { { (wchar_t *)TR_N(L"{name} has a big presentation at work tomorrow and practiced it on the family at dinner. Twice. The kids can now give it too."), 2, gMeC61 } };
static CeEffect gMeX62_0_0[] = { { 4, 10, 0, 0 }, { 6, -5, 0, 0 } };
static CeOutcome gMeO62_0[] = { { 1, -1, 2, (wchar_t *)L"", gMeX62_0_0 } };
static CeOutcome gMeO62_1[] = { { 1, -1, 0, (wchar_t *)TR_N(L"(no effect)"), 0 } };
static CeChoice gMeC62[] = { { (wchar_t *)TR_N(L"Go and Say Goodbye"), 1, gMeO62_0 }, { (wchar_t *)TR_N(L"Sign the Card Only"), 1, gMeO62_1 } };
static CePage gMeP62[] = { { (wchar_t *)TR_N(L"Subject: Farewell for Dot\n\nHi {name}, Dot from accounting retires on Friday after thirty-one years. She trained half the office, including you. There will be cake, a card everyone signs, and probably some crying near the copier."), 2, gMeC62 } };
static CeEffect gMeX63_0_0[] = { { 2, 20, 20, 0 }, { 4, 15, 0, 1 } };
static CeOutcome gMeO63_0[] = { { 1, -1, 2, (wchar_t *)L"", gMeX63_0_0 } };
static CeChoice gMeC63[] = { { (wchar_t *)L"", 1, gMeO63_0 } };
static CePage gMeP63[] = { { (wchar_t *)TR_N(L"{name} got {his} first paycheck from a summer job and spent part of it taking the whole family out for burgers. {He} insisted on paying. {He} also insisted everyone notice {he} was paying."), 1, gMeC63 } };
static CeEffect gMeX64_0_0[] = { { 4, 15, 0, 0 } };
static CeOutcome gMeO64_0[] = { { 1, -1, 1, (wchar_t *)L"", gMeX64_0_0 } };
static CeChoice gMeC64[] = { { (wchar_t *)L"", 1, gMeO64_0 } };
static CePage gMeP64[] = { { (wchar_t *)TR_N(L"Subject: You Made My Week\n\nDear {name}, I just wanted to say thank you for your help last Tuesday. You were patient and kind, and you didn't laugh when I called the stapler \"the clicker.\" I told your manager."), 1, gMeC64 } };
static CeOutcome gMeO65_0[] = { { 1, -1, 0, (wchar_t *)TR_N(L"{name} hears that two people can care about each other so much that they choose to build a life together.\n\n(no effect)"), 0 }, { 1, -1, 0, (wchar_t *)TR_N(L"{name} learns that a best friend and a sweetheart are not always the same thing.\n\n(no effect)"), 0 } };
static CeOutcome gMeO65_1[] = { { 1, -1, 0, (wchar_t *)TR_N(L"{name} hears that a family can have a mom and a dad, two moms, two dads or just one parent, and that love is what makes it a family.\n\n(no effect)"), 0 }, { 1, -1, 0, (wchar_t *)TR_N(L"{name} learns that some grown-ups are happiest on their own, and that's okay too.\n\n(no effect)"), 0 } };
static CeEffect gMeX65_2_1[] = { { 4, 10, 0, 0 } };
static CeOutcome gMeO65_2[] = { { 1, -1, 0, (wchar_t *)TR_N(L"Someone at the table tells the story of meeting a very special person for the first time.\n\n(no effect)"), 0 }, { 1, -1, 1, (wchar_t *)TR_N(L"The story of a very awkward first meeting makes {name} laugh until {he} gets the hiccups."), gMeX65_2_1 } };
static CeOutcome gMeO65_3[] = { { 1, -1, 0, (wchar_t *)TR_N(L"{name} decides that crushes sound like a lot of work and goes back to {his} dessert.\n\n(no effect)"), 0 }, { 1, -1, 0, (wchar_t *)TR_N(L"{name} happily goes back to building a pillow fort.\n\n(no effect)"), 0 } };
static CeChoice gMeC65[] = { { (wchar_t *)TR_N(L"Explain Affection and Choice"), 2, gMeO65_0 }, { (wchar_t *)TR_N(L"Talk About Different Families"), 2, gMeO65_1 }, { (wchar_t *)TR_N(L"Tell a Gentle Family Story"), 2, gMeO65_2 }, { (wchar_t *)TR_N(L"Let the Questions Wait"), 2, gMeO65_3 } };
static CePage gMeP65[] = { { (wchar_t *)TR_N(L"{name} has been watching the grown-ups at home and asks a big question at dinner: \"Why do people fall in love?\""), 4, gMeC65 } };
static CeEffect gMeX66_0_0[] = { { 4, 10, 0, 1 } };
static CeEffect gMeX66_0_1[] = { { 4, 5, 0, 1 } };
static CeOutcome gMeO66_0[] = { { 1, -1, 1, (wchar_t *)TR_N(L"The three couples cut one giant cake together, and the first dance turns into everybody's dance."), gMeX66_0_0 }, { 1, -1, 1, (wchar_t *)TR_N(L"A little rain moves the party under the picnic shelter. Nobody minds."), gMeX66_0_1 } };
static CeEffect gMeX66_1_0[] = { { 2, -10, -10, 0 }, { 4, 10, 0, 0 } };
static CeOutcome gMeO66_1[] = { { 1, -1, 2, (wchar_t *)TR_N(L"{name}'s potato salad is gone in ten minutes."), gMeX66_1_0 } };
static CeEffect gMeX66_2_0[] = { { 6, -10, 0, 0 }, { 4, 10, 0, 0 } };
static CeOutcome gMeO66_2[] = { { 1, -1, 2, (wchar_t *)TR_N(L"{name} hangs paper lanterns in every tree in the park."), gMeX66_2_0 } };
static CeOutcome gMeO66_3[] = { { 1, -1, 0, (wchar_t *)TR_N(L"The couples write back with a thank-you note and a photo of all six of them.\n\n(no effect)"), 0 } };
static CeChoice gMeC66[] = { { (wchar_t *)TR_N(L"Go and Dance"), 2, gMeO66_0 }, { (wchar_t *)TR_N(L"Bring a Dish"), 1, gMeO66_1 }, { (wchar_t *)TR_N(L"Help Decorate"), 1, gMeO66_2 }, { (wchar_t *)TR_N(L"Send a Card"), 1, gMeO66_3 } };
static CePage gMeP66[] = { { (wchar_t *)TR_N(L"Subject: You're Invited!\n\nDear {family} family, three couples on our street are getting married on the same Saturday, so we're throwing one big wedding party in the park for all of them: Rosa and Dan, Mike and Theo, and Grace and June. Everyone is welcome. Bring your dancing shoes!"), 4, gMeC66 } };
static CeOutcome gMeO67_0[] = { { 1, -1, 0, (wchar_t *)TR_N(L"Friends start using it right away, and it sounds just right.\n\n(no effect)"), 0 }, { 1, -1, 0, (wchar_t *)TR_N(L"A few friends need reminders, but everyone makes a sincere effort.\n\n(no effect)"), 0 } };
static CeEffect gMeX67_1_0[] = { { 4, 10, 0, 1 } };
static CeOutcome gMeO67_1[] = { { 1, -1, 1, (wchar_t *)TR_N(L"The family bakes a cake with {chosen} written on top in icing."), gMeX67_1_0 }, { 1, -1, 0, (wchar_t *)TR_N(L"{name} decides a quiet \"congratulations\" at dinner feels better.\n\n(no effect)"), 0 } };
static CeEffect gMeX67_2_0[] = { { 4, 10, 0, 0 } };
static CeOutcome gMeO67_2[] = { { 1, -1, 1, (wchar_t *)TR_N(L"{name} smiles every time someone at home says {chosen} out loud."), gMeX67_2_0 }, { 1, -1, 0, (wchar_t *)TR_N(L"{name} tries out one more name before deciding.\n\n(no effect)"), 0 } };
static CeOutcome gMeO67_3[] = { { 1, -1, 0, (wchar_t *)TR_N(L"Nobody asks for a reason, and nobody needs one.\n\n(no effect)"), 0 }, { 1, -1, 0, (wchar_t *)TR_N(L"A few weeks later, {name} shares what the name means, when ready.\n\n(no effect)"), 0 } };
static CeChoice gMeC67[] = { { (wchar_t *)TR_N(L"Tell Friends the New Name"), 2, gMeO67_0 }, { (wchar_t *)TR_N(L"Ask for a Small Celebration"), 2, gMeO67_1 }, { (wchar_t *)TR_N(L"Try the Name at Home First"), 2, gMeO67_2 }, { (wchar_t *)TR_N(L"Skip the Explanation"), 2, gMeO67_3 } };
static CePage gMeP67[] = { { (wchar_t *)TR_N(L"{name} has been thinking about a new name, {chosen}, one that feels more like {his} own, and asks the family to try it out."), 4, gMeC67 } };
static CeOutcome gMeO68_0[] = { { 1, -1, 0, (wchar_t *)TR_N(L"The one {name} picks listens warmly and keeps it safe.\n\n(no effect)"), 0 }, { 1, -1, 0, (wchar_t *)TR_N(L"They aren't sure what to say, so they ask how they can help.\n\n(no effect)"), 0 } };
static CeOutcome gMeO68_1[] = { { 1, -1, 0, (wchar_t *)TR_N(L"Writing it in a notebook makes the words easier to find.\n\n(no effect)"), 0 }, { 1, -1, 0, (wchar_t *)TR_N(L"{name} decides the notebook is just for {him}.\n\n(no effect)"), 0 } };
static CeEffect gMeX68_2_0[] = { { 4, 10, 0, 0 } };
static CeOutcome gMeO68_2[] = { { 1, -1, 1, (wchar_t *)TR_N(L"{name} feels relieved to go at {his} own pace."), gMeX68_2_0 }, { 1, -1, 0, (wchar_t *)TR_N(L"A kind talk at breakfast helps {name} decide to share it sooner.\n\n(no effect)"), 0 } };
static CeOutcome gMeO68_3[] = { { 1, -1, 0, (wchar_t *)TR_N(L"{name} feels heard without telling everything.\n\n(no effect)"), 0 }, { 1, -1, 0, (wchar_t *)TR_N(L"The family respects {name}'s privacy and doesn't ask for more.\n\n(no effect)"), 0 } };
static CeChoice gMeC68[] = { { (wchar_t *)TR_N(L"Tell One Trusted Person"), 2, gMeO68_0 }, { (wchar_t *)TR_N(L"Write It Down First"), 2, gMeO68_1 }, { (wchar_t *)TR_N(L"Wait Until Ready"), 2, gMeO68_2 }, { (wchar_t *)TR_N(L"Share Only Part of It"), 2, gMeO68_3 } };
static CePage gMeP68[] = { { (wchar_t *)TR_N(L"{name} wants to tell the family something important about who {he} is, but isn't ready for everyone to know at once."), 4, gMeC68 } };
static CeOutcome gMeO69_0[] = { { 1, -1, 0, (wchar_t *)TR_N(L"The friend says that's exactly what they needed to hear.\n\n(no effect)"), 0 }, { 1, -1, 0, (wchar_t *)TR_N(L"{name} admits to feeling unsure, but stays just as close.\n\n(no effect)"), 0 } };
static CeOutcome gMeO69_1[] = { { 1, -1, 0, (wchar_t *)TR_N(L"The friend answers what they're comfortable sharing.\n\n(no effect)"), 0 }, { 1, -1, 0, (wchar_t *)TR_N(L"The friend asks for a little privacy, and {name} respects it.\n\n(no effect)"), 0 } };
static CeOutcome gMeO69_2[] = { { 1, -1, 0, (wchar_t *)TR_N(L"{name} gets more comfortable with a few new words.\n\n(no effect)"), 0 }, { 1, -1, 0, (wchar_t *)TR_N(L"{name} realizes a good friend doesn't need every detail to be there for someone.\n\n(no effect)"), 0 } };
static CeOutcome gMeO69_3[] = { { 1, -1, 0, (wchar_t *)TR_N(L"They spend the afternoon playing video games, same as always.\n\n(no effect)"), 0 }, { 1, -1, 0, (wchar_t *)TR_N(L"They agree to talk about it again only if the friend wants to.\n\n(no effect)"), 0 } };
static CeChoice gMeC69[] = { { (wchar_t *)TR_N(L"Say the Friendship Matters"), 2, gMeO69_0 }, { (wchar_t *)TR_N(L"Ask Respectful Questions"), 2, gMeO69_1 }, { (wchar_t *)TR_N(L"Listen and Learn"), 2, gMeO69_2 }, { (wchar_t *)TR_N(L"Hang Out Like Always"), 2, gMeO69_3 } };
static CePage gMeP69[] = { { (wchar_t *)TR_N(L"{name}'s best friend shared some big personal news today about who they are. {name} was surprised, and wants to answer kindly."), 4, gMeC69 } };
static CeOutcome gMeO70_0[] = { { 1, -1, 0, (wchar_t *)TR_N(L"The child feels safe and loved.\n\n(no effect)"), 0 }, { 1, -1, 0, (wchar_t *)TR_N(L"The child is glad, and then asks for a little quiet time.\n\n(no effect)"), 0 } };
static CeOutcome gMeO70_1[] = { { 1, -1, 0, (wchar_t *)TR_N(L"{name} helps choose how to spell the new name, and a favorite shirt.\n\n(no effect)"), 0 }, { 1, -1, 0, (wchar_t *)TR_N(L"The child only asks {name} to listen.\n\n(no effect)"), 0 } };
static CeOutcome gMeO70_2[] = { { 1, -1, 0, (wchar_t *)TR_N(L"Little by little, the whole family gets used to it.\n\n(no effect)"), 0 }, { 1, -1, 0, (wchar_t *)TR_N(L"{name} slips up now and then, and corrects it gently.\n\n(no effect)"), 0 } };
static CeOutcome gMeO70_3[] = { { 1, -1, 0, (wchar_t *)TR_N(L"The child chooses who to tell, and when.\n\n(no effect)"), 0 }, { 1, -1, 0, (wchar_t *)TR_N(L"The child wants to keep it in the family for now.\n\n(no effect)"), 0 } };
static CeChoice gMeC70[] = { { (wchar_t *)TR_N(L"Hug Your Child First"), 2, gMeO70_0 }, { (wchar_t *)TR_N(L"Ask What Would Help"), 2, gMeO70_1 }, { (wchar_t *)TR_N(L"Practice the New Name"), 2, gMeO70_2 }, { (wchar_t *)TR_N(L"Let the Child Decide Who to Tell"), 2, gMeO70_3 } };
static CePage gMeP70[] = { { (wchar_t *)TR_N(L"One of {name}'s children asks to be called by a different name, and to dress a little differently. {name} wants to understand."), 4, gMeC70 } };
static CeEffect gMeX71_0_0[] = { { 4, 10, 0, 0 } };
static CeOutcome gMeO71_0[] = { { 1, -1, 1, (wchar_t *)TR_N(L"Everyone shares a story about the great-grandparent, and the name feels even more right."), gMeX71_0_0 }, { 1, -1, 0, (wchar_t *)TR_N(L"Nobody remembers much, but a faded letter in the album says the great-grandparent loved to dance.\n\n(no effect)"), 0 } };
static CeEffect gMeX71_1_0[] = { { 4, 5, 0, 1 } };
static CeOutcome gMeO71_1[] = { { 1, -1, 1, (wchar_t *)TR_N(L"The family practices the name at dinner. It takes a few tries, and then it sticks."), gMeX71_1_0 } };
static CeOutcome gMeO71_2[] = { { 1, -1, 0, (wchar_t *)TR_N(L"{name} decides to keep it close as a middle name for now.\n\n(no effect)"), 0 } };
static CeChoice gMeC71[] = { { (wchar_t *)TR_N(L"Ask the Family About Them"), 2, gMeO71_0 }, { (wchar_t *)TR_N(L"Try It at Home First"), 1, gMeO71_1 }, { (wchar_t *)TR_N(L"Keep It as a Middle Name"), 1, gMeO71_2 } };
static CePage gMeP71[] = { { (wchar_t *)TR_N(L"{name} has been looking through old family photos and finds a great-grandparent's name that feels like a perfect fit. {name} wonders about going by it."), 3, gMeC71 } };
static CeEffect gMeX72_0_0[] = { { 4, 10, 0, 0 } };
static CeOutcome gMeO72_0[] = { { 1, -1, 1, (wchar_t *)TR_N(L"The family makes a banner with {chosen} on it, and {name} laughs harder than anyone."), gMeX72_0_0 } };
static CeOutcome gMeO72_1[] = { { 1, -1, 0, (wchar_t *)TR_N(L"{name} says life is too short to answer to a name that never fit.\n\n(no effect)"), 0 } };
static CeOutcome gMeO72_2[] = { { 1, -1, 0, (wchar_t *)TR_N(L"Everyone slips up once or twice, and {name} gently corrects them each time.\n\n(no effect)"), 0 } };
static CeChoice gMeC72[] = { { (wchar_t *)TR_N(L"Throw a Little Party"), 1, gMeO72_0 }, { (wchar_t *)TR_N(L"Ask Why Now"), 1, gMeO72_1 }, { (wchar_t *)TR_N(L"Practice Together"), 1, gMeO72_2 } };
static CePage gMeP72[] = { { (wchar_t *)TR_N(L"{name} tells the family that {he} has never liked {his} first name, and that it's never too late to go by a new name: {chosen}."), 3, gMeC72 } };
static CeEffect gMeX73_0_0[] = { { 4, 5, 0, 0 } };
static CeOutcome gMeO73_0[] = { { 1, -1, 1, (wchar_t *)TR_N(L"{name} practices on the way in and gets it right on the first try."), gMeX73_0_0 } };
static CeOutcome gMeO73_1[] = { { 1, -1, 0, (wchar_t *)TR_N(L"The coworker is glad {name} asked, and shows how to say it.\n\n(no effect)"), 0 } };
static CeEffect gMeX73_2_0[] = { { 4, 5, 0, 0 } };
static CeOutcome gMeO73_2[] = { { 1, -1, 1, (wchar_t *)TR_N(L"When someone slips up, {name} quietly says {chosen}, and the coworker gives a grateful nod."), gMeX73_2_0 } };
static CeChoice gMeC73[] = { { (wchar_t *)TR_N(L"Practice It Out Loud"), 1, gMeO73_0 }, { (wchar_t *)TR_N(L"Ask the Coworker"), 1, gMeO73_1 }, { (wchar_t *)TR_N(L"Correct Others Kindly"), 1, gMeO73_2 } };
static CePage gMeP73[] = { { (wchar_t *)TR_N(L"A coworker of {name}'s has started going by a new name, {chosen}, and asked everyone at work to use it. {name} wants to get it right."), 3, gMeC73 } };
static CeEffect gMeX74_0_0[] = { { 4, 10, 0, 0 } };
static CeOutcome gMeO74_0[] = { { 1, -1, 1, (wchar_t *)TR_N(L"The family hugs {name} all at once."), gMeX74_0_0 } };
static CeEffect gMeX74_1_0[] = { { 4, 10, 0, 0 } };
static CeOutcome gMeO74_1[] = { { 1, -1, 1, (wchar_t *)TR_N(L"{name} says it feels like setting down a heavy bag after a long walk."), gMeX74_1_0 } };
static CeEffect gMeX74_2_1[] = { { 4, 5, 0, 1 } };
static CeOutcome gMeO74_2[] = { { 1, -1, 0, (wchar_t *)TR_N(L"{name} answers a few and saves the rest for another day.\n\n(no effect)"), 0 }, { 1, -1, 1, (wchar_t *)TR_N(L"{name} tells the story of the first time {he} knew, and everyone listens."), gMeX74_2_1 } };
static CeChoice gMeC74[] = { { (wchar_t *)TR_N(L"Give a Big Hug"), 1, gMeO74_0 }, { (wchar_t *)TR_N(L"Say Thank You for Telling Us"), 1, gMeO74_1 }, { (wchar_t *)TR_N(L"Ask Gentle Questions"), 2, gMeO74_2 } };
static CePage gMeP74[] = { { (wchar_t *)TR_N(L"{name} gathers the family in the living room. After many years of keeping it private, {name} wants everyone to know that {he} is gay."), 3, gMeC74 } };
static CeOutcome gMeO75_0[] = { { 1, -1, 0, (wchar_t *)TR_N(L"{name} hears that sometimes people choose a name that fits them better, and that using it is a way to be kind.\n\n(no effect)"), 0 } };
static CeEffect gMeX75_1_0[] = { { 4, 5, 0, 0 } };
static CeOutcome gMeO75_1[] = { { 1, -1, 1, (wchar_t *)TR_N(L"{name} practices saying {chosen} until it's easy."), gMeX75_1_0 } };
static CeEffect gMeX75_2_0[] = { { 4, 5, 0, 0 } };
static CeOutcome gMeO75_2[] = { { 1, -1, 1, (wchar_t *)TR_N(L"{name} draws a card with {chosen} in big, bright letters."), gMeX75_2_0 } };
static CeChoice gMeC75[] = { { (wchar_t *)TR_N(L"Explain Simply"), 1, gMeO75_0 }, { (wchar_t *)TR_N(L"Practice the New Name"), 1, gMeO75_1 }, { (wchar_t *)TR_N(L"Draw a Welcome Back Card"), 1, gMeO75_2 } };
static CePage gMeP75[] = { { (wchar_t *)TR_N(L"{name}'s teacher came back after the break with a new name, {chosen}, and {name} has a lot of questions about it."), 3, gMeC75 } };
static CeEffect gMeX76_0_0[] = { { 4, 5, 0, 1 } };
static CeOutcome gMeO76_0[] = { { 1, -1, 1, (wchar_t *)TR_N(L"Hearing it from {name} first makes {chosen} feel real to {spouse}."), gMeX76_0_0 } };
static CeOutcome gMeO76_1[] = { { 1, -1, 0, (wchar_t *)TR_N(L"They spend the evening trying out spellings on sticky notes.\n\n(no effect)"), 0 } };
static CeOutcome gMeO76_2[] = { { 1, -1, 0, (wchar_t *)TR_N(L"{spouse}'s only wish is for {name} to use {chosen} at home first.\n\n(no effect)"), 0 } };
static CeChoice gMeC76[] = { { (wchar_t *)TR_N(L"Say It Sounds Right"), 1, gMeO76_0 }, { (wchar_t *)TR_N(L"Help Choose the Spelling"), 1, gMeO76_1 }, { (wchar_t *)TR_N(L"Ask What Would Help"), 1, gMeO76_2 } };
static CePage gMeP76[] = { { (wchar_t *)TR_N(L"{spouse} has been thinking about going by a new name, {chosen}, and asks what {name} thinks."), 3, gMeC76 } };
static CeEffect gMeX77_0_0[] = { { 4, 5, 0, 0 } };
static CeOutcome gMeO77_0[] = { { 1, -1, 1, (wchar_t *)TR_N(L"The relative says, \"Fair enough,\" and asks about the garden instead."), gMeX77_0_0 } };
static CeOutcome gMeO77_1[] = { { 1, -1, 0, (wchar_t *)TR_N(L"{name} talks about a new recipe, and the call ends with laughter.\n\n(no effect)"), 0 } };
static CeEffect gMeX77_2_0[] = { { 4, 5, 0, 1 } };
static CeOutcome gMeO77_2[] = { { 1, -1, 1, (wchar_t *)TR_N(L"The relative comes for dinner and never brings it up again."), gMeX77_2_0 } };
static CeChoice gMeC77[] = { { (wchar_t *)TR_N(L"Stand Firm"), 1, gMeO77_0 }, { (wchar_t *)TR_N(L"Change the Subject"), 1, gMeO77_1 }, { (wchar_t *)TR_N(L"Invite Them Over"), 1, gMeO77_2 } };
static CePage gMeP77[] = { { (wchar_t *)TR_N(L"A nosy relative calls to ask when {name} will settle down. {name} explains that {he} isn't looking for romance, and is perfectly happy with friends, family and a good book."), 3, gMeC77 } };
static CeEffect gMeX78_0_0[] = { { 4, 10, 0, 0 } };
static CeOutcome gMeO78_0[] = { { 1, -1, 1, (wchar_t *)TR_N(L"{name} draws everyone holding hands, in every color in the box."), gMeX78_0_0 } };
static CeEffect gMeX78_1_0[] = { { 4, 5, 0, 1 } };
static CeOutcome gMeO78_1[] = { { 1, -1, 1, (wchar_t *)TR_N(L"The rainbow stretches across three driveways, and the neighbors add their names under it."), gMeX78_1_0 } };
static CeEffect gMeX78_2_0[] = { { 6, -5, 0, 0 }, { 4, 5, 0, 0 } };
static CeOutcome gMeO78_2[] = { { 1, -1, 2, (wchar_t *)TR_N(L"{name} shares the chalk with the kids next door and makes two new friends."), gMeX78_2_0 } };
static CeChoice gMeC78[] = { { (wchar_t *)TR_N(L"Draw the Whole Family"), 1, gMeO78_0 }, { (wchar_t *)TR_N(L"Draw a Big Rainbow"), 1, gMeO78_1 }, { (wchar_t *)TR_N(L"Share the Chalk"), 1, gMeO78_2 } };
static CePage gMeP78[] = { { (wchar_t *)TR_N(L"The neighborhood is having a chalk day for \"families of every kind,\" and {name} wants to draw something on the sidewalk out front."), 3, gMeC78 } };
static CeEffect gMeX79_0_0[] = { { 6, -10, 0, 0 }, { 4, 10, 0, 0 } };
static CeOutcome gMeO79_0[] = { { 1, -1, 2, (wchar_t *)TR_N(L"{name} dances until {his} feet hurt and comes home grinning."), gMeX79_0_0 } };
static CeEffect gMeX79_1_0[] = { { 4, 5, 0, 0 } };
static CeOutcome gMeO79_1[] = { { 1, -1, 1, (wchar_t *)TR_N(L"{name} makes two new friends over a bowl of popcorn."), gMeX79_1_0 } };
static CeOutcome gMeO79_2[] = { { 1, -1, 0, (wchar_t *)TR_N(L"{name} stays home, glad to know the door is open next time.\n\n(no effect)"), 0 } };
static CeChoice gMeC79[] = { { (wchar_t *)TR_N(L"Dance All Night"), 1, gMeO79_0 }, { (wchar_t *)TR_N(L"Help Make the Snacks"), 1, gMeO79_1 }, { (wchar_t *)TR_N(L"Stay Home This Time"), 1, gMeO79_2 } };
static CePage gMeP79[] = { { (wchar_t *)TR_N(L"{name} is invited to a party where the only rule is \"come as you are.\" Nobody asks anyone to explain themselves, just what music they like."), 3, gMeC79 } };
static CeEffect gMeX80_0_0[] = { { 4, 5, 0, 1 } };
static CeOutcome gMeO80_0[] = { { 1, -1, 1, (wchar_t *)TR_N(L"The children's librarian reads a story so funny that everybody snorts."), gMeX80_0_0 } };
static CeEffect gMeX80_1_0[] = { { 6, -10, 0, 0 }, { 4, 10, 0, 0 } };
static CeOutcome gMeO80_1[] = { { 1, -1, 2, (wchar_t *)TR_N(L"{name} reads a story aloud and gets a round of applause."), gMeX80_1_0 } };
static CeOutcome gMeO80_2[] = { { 1, -1, 0, (wchar_t *)TR_N(L"The librarian pins it up on the board by the front desk.\n\n(no effect)"), 0 } };
static CeChoice gMeC80[] = { { (wchar_t *)TR_N(L"Bring Everyone"), 1, gMeO80_0 }, { (wchar_t *)TR_N(L"Volunteer to Read"), 1, gMeO80_1 }, { (wchar_t *)TR_N(L"Send a Thank-You Note"), 1, gMeO80_2 } };
static CePage gMeP80[] = { { (wchar_t *)TR_N(L"Subject: Families Day at the Library\n\nDear {family} family, this Saturday the library is celebrating families of every kind: big ones, small ones, one-parent families, two-mom and two-dad families, and grandparents raising grandkids. There will be story time, crafts and cookies. Please join us!"), 3, gMeC80 } };
static CeEffect gMeX81_0_0[] = { { 4, 10, 0, 1 } };
static CeOutcome gMeO81_0[] = { { 1, -1, 1, (wchar_t *)TR_N(L"The friend says yes, and the whole family welcomes its newest member with a big group hug."), gMeX81_0_0 } };
static CeEffect gMeX81_1_0[] = { { 4, 5, 0, 1 } };
static CeOutcome gMeO81_1[] = { { 1, -1, 1, (wchar_t *)TR_N(L"They settle on \"honorary family,\" and the friend says it sounds just right."), gMeX81_1_0 } };
static CeEffect gMeX81_2_0[] = { { 4, 5, 0, 0 } };
static CeOutcome gMeO81_2[] = { { 1, -1, 1, (wchar_t *)TR_N(L"The friend smiles and says no title is needed: they have been family all along."), gMeX81_2_0 } };
static CeChoice gMeC81[] = { { (wchar_t *)TR_N(L"Honor the Bond"), 1, gMeO81_0 }, { (wchar_t *)TR_N(L"Ask What to Call Them"), 1, gMeO81_1 }, { (wchar_t *)TR_N(L"Keep It Simple"), 1, gMeO81_2 } };
static CePage gMeP81[] = { { (wchar_t *)TR_N(L"{name}'s oldest friend has come to every birthday and every holiday for years. Tonight {name} asks the friend to make it official: family by choice, not by blood."), 3, gMeC81 } };
static CeOutcome gMeO82_0[] = { { 1, -1, 0, (wchar_t *)TR_N(L"The friend feels the same way, and the two of them begin courting.\n\n(no effect)"), 0 }, { 1, -1, 0, (wchar_t *)TR_N(L"The friend doesn't share the feelings, but answers warmly, and the friendship stays as close as ever.\n\n(no effect)"), 0 } };
static CeEffect gMeX82_1_1[] = { { 4, 10, 0, 0 } };
static CeOutcome gMeO82_1[] = { { 1, -1, 0, (wchar_t *)TR_N(L"Over long walks and late talks, their connection grows into romance.\n\n(no effect)"), 0 }, { 1, -1, 1, (wchar_t *)TR_N(L"They discover their bond feels more like family."), gMeX82_1_1 } };
static CeOutcome gMeO82_2[] = { { 1, -1, 0, (wchar_t *)TR_N(L"{name} calls a trusted relative, who offers encouragement without making assumptions.\n\n(no effect)"), 0 }, { 1, -1, 0, (wchar_t *)TR_N(L"The relative listens thoughtfully and asks what support would help.\n\n(no effect)"), 0 } };
static CeOutcome gMeO82_3[] = { { 1, -1, 0, (wchar_t *)TR_N(L"{name} becomes more certain of {his} feelings.\n\n(no effect)"), 0 }, { 1, -1, 0, (wchar_t *)TR_N(L"{name} decides no confession is needed to value the friendship.\n\n(no effect)"), 0 } };
static CeChoice gMeC82[] = { { (wchar_t *)TR_N(L"Tell the Friend"), 2, gMeO82_0 }, { (wchar_t *)TR_N(L"Spend More Time Together"), 2, gMeO82_1 }, { (wchar_t *)TR_N(L"Speak with a Trusted Relative"), 2, gMeO82_2 }, { (wchar_t *)TR_N(L"Reflect Before Acting"), 2, gMeO82_3 } };
static CePage gMeP82[] = { { (wchar_t *)TR_N(L"{name} has realized that {he} has romantic feelings for a close friend of the same sex, someone from across town whom {he} has known for years."), 4, gMeC82 } };
static CeEffect gMeX83_0_0[] = { { 4, 10, 0, 0 }, { 4, 10, 0, 2 } };
static CeOutcome gMeO83_0[] = { { 1, -1, 2, (wchar_t *)TR_N(L"{name} says so out loud, and {spouse} says the same. They hold hands all the way home."), gMeX83_0_0 }, { 1, -1, 0, (wchar_t *)TR_N(L"{spouse} laughs and says some things don't need saying, and {name} is glad to agree.\n\n(no effect)"), 0 } };
static CeEffect gMeX83_1_0[] = { { 4, 10, 0, 0 }, { 4, 10, 0, 2 } };
static CeOutcome gMeO83_1[] = { { 1, -1, 2, (wchar_t *)TR_N(L"They grow closer through the stories of their lives together."), gMeX83_1_0 }, { 1, -1, 0, (wchar_t *)TR_N(L"They enjoy remembering the past, and nothing needs to change.\n\n(no effect)"), 0 } };
static CeEffect gMeX83_2_0[] = { { 4, 10, 0, 0 }, { 4, 10, 0, 2 } };
static CeOutcome gMeO83_2[] = { { 1, -1, 2, (wchar_t *)TR_N(L"{name} and {spouse} dance every slow song and come home happy."), gMeX83_2_0 }, { 1, -1, 0, (wchar_t *)TR_N(L"They decide a quiet afternoon on the porch suits them better.\n\n(no effect)"), 0 } };
static CeOutcome gMeO83_3[] = { { 1, -1, 0, (wchar_t *)TR_N(L"Their afternoons grow a little longer and a little sweeter.\n\n(no effect)"), 0 }, { 1, -1, 0, (wchar_t *)TR_N(L"They cherish each other's company without needing a label for it.\n\n(no effect)"), 0 } };
static CeChoice gMeC83[] = { { (wchar_t *)TR_N(L"Speak Openly"), 2, gMeO83_0 }, { (wchar_t *)TR_N(L"Share a Favorite Memory"), 2, gMeO83_1 }, { (wchar_t *)TR_N(L"Go to the Neighborhood Dance Together"), 2, gMeO83_2 }, { (wchar_t *)TR_N(L"Give It Time"), 2, gMeO83_3 } };
static CePage gMeP83[] = { { (wchar_t *)TR_N(L"{name} and {spouse} have been married for many years, and they still spend long afternoons together. Today {name} wonders whether they are still sweethearts after all this time."), 4, gMeC83 } };
static CeEffect gMeX84_0_0[] = { { 4, 15, 0, 1 }, { 2, -10, -10, 0 } };
static CeOutcome gMeO84_0[] = { { 1, -1, 2, (wchar_t *)TR_N(L"\"Of course,\" says the friend. \"I'd be honored.\" The ceremony is small and simple, in the backyard at sunset, with a few friends and a lot of flowers. The friend says the old words. {name} and {spouse} hold hands the whole time, trying not to cry and both failing. Afterward, everyone eats far too much cake. It's a very good evening."), gMeX84_0_0 } };
static CeEffect gMeX84_1_0[] = { { 4, 15, 0, 1 }, { 2, -10, -10, 0 } };
static CeOutcome gMeO84_1[] = { { 1, -1, 2, (wchar_t *)TR_N(L"\"What sort of ceremony would you like?\" asks the friend. \"Big? Small? Old words or new ones?\" The two of them look at each other, relieved. \"Small,\" says {name}. \"Old words,\" says {spouse}. \"With cake,\" they both add. The friend laughs. It's small, with old words and a great deal of cake, and exactly what they wanted."), gMeX84_1_0 } };
static CeChoice gMeC84[] = { { (wchar_t *)TR_N(L"The Friend Says Yes at Once"), 1, gMeO84_0 }, { (wchar_t *)TR_N(L"The Friend Asks What They'd Like"), 1, gMeO84_1 } };
static CePage gMeP84[] = { { (wchar_t *)TR_N(L"{name} and {spouse} have been together for a while, and they'd like to renew their vows in the backyard, led by a family friend. They're both a bit nervous asking. The friend listens to them, then smiles."), 2, gMeC84 } };
static CeEffect gMeX85_0_0[] = { { 4, 10, 0, 1 } };
static CeOutcome gMeO85_0[] = { { 1, -1, 1, (wchar_t *)TR_N(L"Their child draws {name}, {spouse} and everyone else holding hands in front of the house. The teacher hangs it right by the classroom door."), gMeX85_0_0 } };
static CeEffect gMeX85_1_0[] = { { 4, 10, 0, 1 } };
static CeOutcome gMeO85_1[] = { { 1, -1, 1, (wchar_t *)TR_N(L"They glue in photos from birthdays and holidays, and their child proudly tells the class about each one."), gMeX85_1_0 } };
static CeEffect gMeX85_2_0[] = { { 4, 10, 0, 1 } };
static CeOutcome gMeO85_2[] = { { 1, -1, 1, (wchar_t *)TR_N(L"{name} and {spouse} both come to school for Family Day, and their child beams when the whole class says hello."), gMeX85_2_0 } };
static CeChoice gMeC85[] = { { (wchar_t *)TR_N(L"Draw the Whole Family"), 1, gMeO85_0 }, { (wchar_t *)TR_N(L"Add Family Photos"), 1, gMeO85_1 }, { (wchar_t *)TR_N(L"Go to Family Day Together"), 1, gMeO85_2 } };
static CePage gMeP85[] = { { (wchar_t *)TR_N(L"It's Family Day at school, and the kids in class are each making a poster about their family. {name}, {spouse} and their child spread out markers and glitter on the kitchen table."), 3, gMeC85 } };
static CeEffect gMeX86_0_0[] = { { 20, 1, 0, 0 }, { 4, 10, 0, 0 } };
static CeOutcome gMeO86_0[] = { { 1, -1, 2, (wchar_t *)TR_N(L"{name} smiles at the new look in the mirror."), gMeX86_0_0 }, { 1, -1, 0, (wchar_t *)TR_N(L"{name} experiments for a while, then happily goes back to familiar clothes.\n\n(no effect)"), 0 } };
static CeOutcome gMeO86_1[] = { { 1, -1, 0, (wchar_t *)TR_N(L"{name} finds a favorite shade.\n\n(no effect)"), 0 }, { 1, -1, 0, (wchar_t *)TR_N(L"{name} decides a bigger change can wait for another day.\n\n(no effect)"), 0 } };
static CeOutcome gMeO86_2[] = { { 1, -1, 0, (wchar_t *)TR_N(L"The friend offers warm support.\n\n(no effect)"), 0 }, { 1, -1, 0, (wchar_t *)TR_N(L"The friend listens without needing a label for any of it.\n\n(no effect)"), 0 } };
static CeOutcome gMeO86_3[] = { { 1, -1, 0, (wchar_t *)TR_N(L"{name} feels comfortable waiting.\n\n(no effect)"), 0 }, { 1, -1, 0, (wchar_t *)TR_N(L"Later, {name} tries a few outfits in private.\n\n(no effect)"), 0 } };
static CeChoice gMeC86[] = { { (wchar_t *)TR_N(L"Try the New Look"), 2, gMeO86_0 }, { (wchar_t *)TR_N(L"Change Only the Clothing Color"), 2, gMeO86_1 }, { (wchar_t *)TR_N(L"Talk to a Trusted Friend"), 2, gMeO86_2 }, { (wchar_t *)TR_N(L"Make No Change Yet"), 2, gMeO86_3 } };
static CePage gMeP86[] = { { (wchar_t *)TR_N(L"{name} has found that clothes in the other style, the kind usually worn by the other sex, feel more comfortable. It doesn't change who {name} is. It just feels right."), 4, gMeC86 } };
static CeEffect gMeX87_0_0[] = { { 4, 10, 0, 0 } };
static CeOutcome gMeO87_0[] = { { 1, -1, 1, (wchar_t *)TR_N(L"{name} feels relieved and more at ease with friends."), gMeX87_0_0 }, { 1, -1, 0, (wchar_t *)TR_N(L"A relative needs practice saying {chosen}, but makes a sincere effort.\n\n(no effect)"), 0 } };
static CeEffect gMeX87_1_0[] = { { 20, 1, 0, 0 } };
static CeOutcome gMeO87_1[] = { { 1, -1, 1, (wchar_t *)TR_N(L"{name} enjoys trying the new look, knowing it can be changed back at any time."), gMeX87_1_0 }, { 1, -1, 0, (wchar_t *)TR_N(L"{name} experiments, then decides to wait before changing looks.\n\n(no effect)"), 0 } };
static CeOutcome gMeO87_2[] = { { 1, -1, 0, (wchar_t *)TR_N(L"The trusted adult listens without asking for an explanation.\n\n(no effect)"), 0 }, { 1, -1, 0, (wchar_t *)TR_N(L"The trusted adult asks what support {name} would like at home.\n\n(no effect)"), 0 } };
static CeOutcome gMeO87_3[] = { { 1, -1, 0, (wchar_t *)TR_N(L"{name} feels safe choosing when to tell others.\n\n(no effect)"), 0 }, { 1, -1, 0, (wchar_t *)TR_N(L"Later, {name} decides to share the news with a close friend.\n\n(no effect)"), 0 } };
static CeChoice gMeC87[] = { { (wchar_t *)TR_N(L"Listen and Use the New Name"), 2, gMeO87_0 }, { (wchar_t *)TR_N(L"Try a Look That Can Be Changed Back"), 2, gMeO87_1 }, { (wchar_t *)TR_N(L"Talk with a Trusted Adult"), 2, gMeO87_2 }, { (wchar_t *)TR_N(L"Keep the Conversation Private"), 2, gMeO87_3 } };
static CePage gMeP87[] = { { (wchar_t *)TR_N(L"{name} is almost grown up and wants a new beginning: to be known by a new name, {chosen}, and to try a look in the other style, the kind usually worn by the other sex."), 4, gMeC87 } };
static CeEffect gMeX88_0_0[] = { { 20, 1, 0, 0 }, { 4, 10, 0, 0 } };
static CeEffect gMeX88_0_1[] = { { 20, 1, 0, 0 }, { 4, 10, 0, 0 } };
static CeOutcome gMeO88_0[] = { { 1, -1, 2, (wchar_t *)TR_N(L"{name} loves seeing the new look in the mirror at last."), gMeX88_0_0 }, { 1, -1, 2, (wchar_t *)TR_N(L"{name} tries a few outfits and settles on a quieter version of the new look."), gMeX88_0_1 }, { 1, -1, 0, (wchar_t *)TR_N(L"{name} spends the afternoon trying on outfits and decides to think it over a little longer.\n\n(no effect)"), 0 } };
static CeOutcome gMeO88_1[] = { { 1, -1, 0, (wchar_t *)TR_N(L"{name} shares old memories and feels understood.\n\n(no effect)"), 0 }, { 1, -1, 0, (wchar_t *)TR_N(L"{name} keeps the past private and feels respected.\n\n(no effect)"), 0 } };
static CeOutcome gMeO88_2[] = { { 1, -1, 0, (wchar_t *)TR_N(L"The friend responds with love and curiosity.\n\n(no effect)"), 0 }, { 1, -1, 0, (wchar_t *)TR_N(L"The friend takes time to understand, and stays just as fond of {name}.\n\n(no effect)"), 0 } };
static CeOutcome gMeO88_3[] = { { 1, -1, 0, (wchar_t *)TR_N(L"{name} explains that clothes alone don't define anyone, and the family agrees.\n\n(no effect)"), 0 } };
static CeChoice gMeC88[] = { { (wchar_t *)TR_N(L"Help Choose a New Look"), 3, gMeO88_0 }, { (wchar_t *)TR_N(L"Listen to the Story Behind It"), 2, gMeO88_1 }, { (wchar_t *)TR_N(L"Invite a Trusted Friend Over"), 2, gMeO88_2 }, { (wchar_t *)TR_N(L"Make No Assumptions"), 1, gMeO88_3 } };
static CePage gMeP88[] = { { (wchar_t *)TR_N(L"After many years, {name} tells the family that it's time for a different look: clothes in the other style, the kind usually worn by the other sex. It's never too late to feel at home in what you wear."), 4, gMeC88 } };
static CeOutcome gMeO89_0[] = { { 1, -1, 0, (wchar_t *)TR_N(L"The family starts using the new name, {chosen}, and words, with affection.\n\n(no effect)"), 0 }, { 1, -1, 0, (wchar_t *)TR_N(L"The family asks a few respectful questions and practices.\n\n(no effect)"), 0 } };
static CeEffect gMeX89_1_0[] = { { 20, 1, 0, 0 }, { 4, 10, 0, 0 } };
static CeOutcome gMeO89_1[] = { { 1, -1, 2, (wchar_t *)TR_N(L"{name} feels more comfortable with the new look."), gMeX89_1_0 }, { 1, -1, 0, (wchar_t *)TR_N(L"{name} would rather wait before changing looks.\n\n(no effect)"), 0 } };
static CeEffect gMeX89_2_0[] = { { 4, 10, 0, 0 }, { 4, 10, 0, 2 } };
static CeOutcome gMeO89_2[] = { { 1, -1, 2, (wchar_t *)TR_N(L"The family shares a quiet, happy moment with {name}."), gMeX89_2_0 }, { 1, -1, 0, (wchar_t *)TR_N(L"{name} would rather skip the fuss, and feels supported anyway.\n\n(no effect)"), 0 } };
static CeOutcome gMeO89_3[] = { { 1, -1, 0, (wchar_t *)TR_N(L"{name} makes changes gradually and confidently.\n\n(no effect)"), 0 }, { 1, -1, 0, (wchar_t *)TR_N(L"{name} decides that some things about the way {name} dresses don't need to change.\n\n(no effect)"), 0 } };
static CeChoice gMeC89[] = { { (wchar_t *)TR_N(L"Ask What Name and Words to Use"), 2, gMeO89_0 }, { (wchar_t *)TR_N(L"Offer to Help with a New Look"), 2, gMeO89_1 }, { (wchar_t *)TR_N(L"Celebrate Privately"), 2, gMeO89_2 }, { (wchar_t *)TR_N(L"Let Them Set the Pace"), 2, gMeO89_3 } };
static CePage gMeP89[] = { { (wchar_t *)TR_N(L"{name} gathers the family to share something important: {name}'s gender is not the one everyone assumed."), 4, gMeC89 } };
static CeEffect gMeX90_0_0[] = { { 20, 1, 0, 0 } };
static CeOutcome gMeO90_0[] = { { 1, -1, 1, (wchar_t *)TR_N(L"{name} and {spouse} enjoy a playful afternoon of experimenting, and {name} decides to keep one of the new looks for now."), gMeX90_0_0 }, { 1, -1, 0, (wchar_t *)TR_N(L"One of them prefers familiar clothes, and the other feels supported.\n\n(no effect)"), 0 } };
static CeOutcome gMeO90_1[] = { { 1, -1, 0, (wchar_t *)TR_N(L"They learn not to make assumptions about each other.\n\n(no effect)"), 0 }, { 1, -1, 0, (wchar_t *)TR_N(L"They discover they want different amounts of attention when they go out.\n\n(no effect)"), 0 } };
static CeEffect gMeX90_2_0[] = { { 4, 10, 0, 0 }, { 4, 10, 0, 2 } };
static CeOutcome gMeO90_2[] = { { 1, -1, 2, (wchar_t *)TR_N(L"They enjoy a comfortable new routine."), gMeX90_2_0 }, { 1, -1, 0, (wchar_t *)TR_N(L"They decide not to change anything yet.\n\n(no effect)"), 0 } };
static CeOutcome gMeO90_3[] = { { 1, -1, 0, (wchar_t *)TR_N(L"Their friends respond with affection and curiosity.\n\n(no effect)"), 0 }, { 1, -1, 0, (wchar_t *)TR_N(L"The couple would rather keep it private, and skips the get-together.\n\n(no effect)"), 0 } };
static CeChoice gMeC90[] = { { (wchar_t *)TR_N(L"Try New Looks Together"), 2, gMeO90_0 }, { (wchar_t *)TR_N(L"Ask What Each Person Wants"), 2, gMeO90_1 }, { (wchar_t *)TR_N(L"Choose a Quiet Change"), 2, gMeO90_2 }, { (wchar_t *)TR_N(L"Invite Friends to Celebrate"), 2, gMeO90_3 } };
static CePage gMeP90[] = { { (wchar_t *)TR_N(L"Over the years, {name} and {spouse} have both noticed that their taste in clothes has changed. Maybe it's time to try something new."), 4, gMeC90 } };
static CeEffect gMeX91_0_0[] = { { 4, 10, 0, 0 } };
static CeOutcome gMeO91_0[] = { { 1, -1, 1, (wchar_t *)TR_N(L"{name} feels welcomed without needing to explain."), gMeX91_0_0 }, { 1, -1, 0, (wchar_t *)TR_N(L"A few relatives ask how to say {chosen}, and practice.\n\n(no effect)"), 0 } };
static CeOutcome gMeO91_1[] = { { 1, -1, 0, (wchar_t *)TR_N(L"{name} meets the neighbors at a comfortable pace.\n\n(no effect)"), 0 }, { 1, -1, 0, (wchar_t *)TR_N(L"{name} would rather not be introduced to everyone just yet.\n\n(no effect)"), 0 } };
static CeEffect gMeX91_2_0[] = { { 4, 10, 0, 0 } };
static CeOutcome gMeO91_2[] = { { 1, -1, 1, (wchar_t *)TR_N(L"{name} appreciates the discretion."), gMeX91_2_0 }, { 1, -1, 0, (wchar_t *)TR_N(L"{name} says either name is fine in some places.\n\n(no effect)"), 0 } };
static CeEffect gMeX91_3_0[] = { { 4, 10, 0, 0 } };
static CeOutcome gMeO91_3[] = { { 1, -1, 1, (wchar_t *)TR_N(L"{name} feels in control of {his} own story."), gMeX91_3_0 }, { 1, -1, 0, (wchar_t *)TR_N(L"Later, {name} chooses to explain what {chosen} means.\n\n(no effect)"), 0 } };
static CeChoice gMeC91[] = { { (wchar_t *)TR_N(L"Use the New Name"), 2, gMeO91_0 }, { (wchar_t *)TR_N(L"Offer a Quiet Introduction"), 2, gMeO91_1 }, { (wchar_t *)TR_N(L"Ask If the Old Name Should Stay Private"), 2, gMeO91_2 }, { (wchar_t *)TR_N(L"Let Them Decide When to Share"), 2, gMeO91_3 } };
static CePage gMeP91[] = { { (wchar_t *)TR_N(L"Since marrying {spouse}, {name} has felt more at home in the {family} family every day. Now {name} asks everyone to use a name different from the one {he} arrived with: {chosen}."), 4, gMeC91 } };
static CeEffect gMeX92_0_0[] = { { 21, 0, 0, 0 }, { 4, 10, 0, 0 } };
static CeOutcome gMeO92_0[] = { { 1, -1, 2, (wchar_t *)TR_N(L"{name} loves the bright result."), gMeX92_0_0 }, { 1, -1, 0, (wchar_t *)TR_N(L"The shade comes out differently than expected, and {name} plans to try again later.\n\n(no effect)"), 0 } };
static CeEffect gMeX92_1_0[] = { { 21, 0, 0, 0 } };
static CeOutcome gMeO92_1[] = { { 1, -1, 1, (wchar_t *)TR_N(L"The dye goes on evenly and looks great."), gMeX92_1_0 }, { 1, -1, 0, (wchar_t *)TR_N(L"The friend suggests testing a small amount first.\n\n(no effect)"), 0 } };
static CeEffect gMeX92_2_0[] = { { 21, 0, 0, 0 } };
static CeOutcome gMeO92_2[] = { { 1, -1, 1, (wchar_t *)TR_N(L"{name} feels refreshed without drawing much attention."), gMeX92_2_0 }, { 1, -1, 0, (wchar_t *)TR_N(L"{name} decides the subtle color isn't enough and plans another try.\n\n(no effect)"), 0 } };
static CeOutcome gMeO92_3[] = { { 1, -1, 0, (wchar_t *)TR_N(L"{name} realizes the familiar look still feels right.\n\n(no effect)"), 0 }, { 1, -1, 0, (wchar_t *)TR_N(L"{name} saves the dye for a future celebration.\n\n(no effect)"), 0 } };
static CeChoice gMeC92[] = { { (wchar_t *)TR_N(L"Try a Vivid Dye"), 2, gMeO92_0 }, { (wchar_t *)TR_N(L"Ask a Friend to Help"), 2, gMeO92_1 }, { (wchar_t *)TR_N(L"Choose a Subtle Change"), 2, gMeO92_2 }, { (wchar_t *)TR_N(L"Keep the Natural Color"), 2, gMeO92_3 } };
static CePage gMeP92[] = { { (wchar_t *)TR_N(L"{name} wants a dramatic new hair color, a bold way to show a little more of who {name} is."), 4, gMeC92 } };
// title, kind (1 Email Event, 2 Popup Event), the person's age [low, high) in age units (-1: none),
// needs (bit k: NEEDS k), the event's own filters, each outcome's filters and If: (in choice order),
// its content note, its new name's list (CHOSEN: 0 none, 1 the person's sex, 2 the other, 3 the spouse's,
// 4 either), its page, 1 for a pack event (only with Family Event Packs), and the outcomes whose
// words fix their money (bit k: outcome k in choice order; never scaled by Random Events Scale With Money).
static const MeInfo gMoreEvents[ME_COUNT] = {
    { TR_N(L"The Garden Club Newsletter"), 1, -1, -1, 0x0u, 0x00000000u, { 0x00000000u, 0x00000000u }, { 1, 2 }, 0, 0, gMeP0, 0, 0x0u },   // E01
    { TR_N(L"Lost Cat Found"), 1, -1, -1, 0x0u, 0x00000000u, { 0x00000000u }, { 0 }, 0, 0, gMeP1, 0, 0x1u },   // E02
    { TR_N(L"The Wrong Pizza"), 1, -1, -1, 0x0u, 0x00000000u, { 0x00000000u }, { 0 }, 0, 0, gMeP2, 0, 0x0u },   // E03
    { TR_N(L"Neighborhood Yard Sale"), 1, -1, -1, 0x0u, 0x00000000u, { 0x00000000u, 0x00000000u }, { 0, 0 }, 0, 0, gMeP3, 0, 0x1u },   // E04
    { TR_N(L"The Book Club"), 1, 380, -1, 0x0u, 0x00000000u, { 0x00000000u }, { 0 }, 0, 0, gMeP4, 0, 0x0u },   // E05
    { TR_N(L"Pen Pal"), 1, 120, 380, 0x0u, 0x00000000u, { 0x00000000u }, { 0 }, 0, 0, gMeP5, 0, 0x0u },   // E06
    { TR_N(L"Library Late Fee Amnesty"), 1, -1, -1, 0x0u, 0x00000000u, { 0x00000000u }, { 0 }, 0, 0, gMeP6, 0, 0x1u },   // E07
    { TR_N(L"Coupon Mix-Up"), 1, -1, -1, 0x0u, 0x00000000u, { 0x00000000u }, { 0 }, 0, 0, gMeP7, 0, 0x0u },   // E08
    { TR_N(L"The Talent Show"), 1, 100, 280, 0x0u, 0x00000000u, { 0x00000000u, 0x00000000u, 0x00000000u }, { 0, 0, 0 }, 0, 0, gMeP8, 0, 0x0u },   // E09
    { TR_N(L"Recipe Swap"), 1, -1, -1, 0x0u, 0x00000000u, { 0x00000000u }, { 0 }, 0, 0, gMeP9, 0, 0x0u },   // E10
    { TR_N(L"Power Company Survey"), 1, -1, -1, 0x0u, 0x00000000u, { 0x00000000u, 0x00000000u }, { 0, 0 }, 0, 0, gMeP10, 0, 0x0u },   // E11
    { TR_N(L"The Marathon"), 1, 380, -1, 0x0u, 0x00000000u, { 0x00000000u, 0x00000000u }, { 0, 0 }, 0, 0, gMeP11, 0, 0x0u },   // E12
    { TR_N(L"Old Photo Found"), 1, 380, -1, 0x0u, 0x00200000u, { 0x00000000u }, { 0 }, 0, 0, gMeP12, 0, 0x0u },   // E13
    { TR_N(L"Utility Rebate"), 1, -1, -1, 0x0u, 0x00000000u, { 0x00000000u }, { 0 }, 0, 0, gMeP13, 0, 0x0u },   // E14
    { TR_N(L"The Hiccup Cure"), 1, 100, -1, 0x0u, 0x00000000u, { 0x00000000u }, { 0 }, 0, 0, gMeP14, 0, 0x0u },   // E15
    { TR_N(L"Science Fair Volunteer"), 1, 380, -1, 0x0u, 0x00000000u, { 0x00000000u, 0x00000000u }, { 0, 0 }, 0, 0, gMeP15, 0, 0x0u },   // E16
    { TR_N(L"Wrong Address Package"), 1, -1, -1, 0x0u, 0x00000000u, { 0x00000000u }, { 0 }, 0, 0, gMeP16, 0, 0x0u },   // E17
    { TR_N(L"Thank You From the Food Bank"), 1, -1, -1, 0x0u, 0x00000000u, { 0x00000000u, 0x00000000u }, { 0, 0 }, 0, 0, gMeP17, 0, 0x0u },   // E18
    { TR_N(L"A Letter From the Mayor"), 1, -1, -1, 0x0u, 0x00000000u, { 0x00000000u, 0x00000000u }, { 3, 4 }, 0, 0, gMeP18, 0, 0x0u },   // E19
    { TR_N(L"Lost Glove"), 1, -1, -1, 0x0u, 0x00000000u, { 0x00000000u }, { 0 }, 0, 0, gMeP19, 0, 0x0u },   // E20
    { TR_N(L"The Ice Cream Truck"), 2, 100, 280, 0x0u, 0x00000000u, { 0x00000000u, 0x00000000u }, { 0, 0 }, 0, 0, gMeP20, 0, 0x1u },   // P01
    { TR_N(L"Rainy Day Puddles"), 2, 100, 280, 0x0u, 0x00000000u, { 0x00000000u }, { 0 }, 0, 0, gMeP21, 0, 0x0u },   // P02
    { TR_N(L"The Squirrel Thief"), 2, -1, -1, 0x0u, 0x00000000u, { 0x00000000u }, { 0 }, 0, 0, gMeP22, 0, 0x0u },   // P03
    { TR_N(L"The Broken Sprinkler"), 2, -1, -1, 0x0u, 0x00000000u, { 0x00000000u, 0x00000000u }, { 0, 0 }, 0, 0, gMeP23, 0, 0x0u },   // P04
    { TR_N(L"Movie Night"), 2, -1, -1, 0x2u, 0x00000000u, { 0x00000000u }, { 0 }, 0, 0, gMeP24, 0, 0x0u },   // P05
    { TR_N(L"Surprise Bake Sale Leftovers"), 2, -1, -1, 0x0u, 0x00000000u, { 0x00000000u }, { 0 }, 0, 0, gMeP25, 0, 0x0u },   // P06
    { TR_N(L"The Garage Band"), 2, 280, 380, 0x0u, 0x00000000u, { 0x00000000u, 0x00000000u }, { 0, 0 }, 0, 0, gMeP26, 0, 0x0u },   // P07
    { TR_N(L"Spring Cleaning"), 2, -1, -1, 0x0u, 0x00000000u, { 0x00000000u, 0x00000000u }, { 0, 0 }, 0, 0, gMeP27, 0, 0x0u },   // P08
    { TR_N(L"A Stray Puppy"), 2, 100, -1, 0x0u, 0x00000000u, { 0x00000000u }, { 0 }, 0, 0, gMeP28, 0, 0x0u },   // P09
    { TR_N(L"Power Nap"), 2, 380, -1, 0x0u, 0x00000000u, { 0x00000000u }, { 0 }, 0, 0, gMeP29, 0, 0x0u },   // P10
    { TR_N(L"The Lemonade Stand"), 2, 120, 280, 0x0u, 0x00000000u, { 0x00000000u, 0x00000000u }, { 0, 0 }, 0, 0, gMeP30, 0, 0x0u },   // P11
    { TR_N(L"Fireflies"), 2, -1, -1, 0x4u, 0x02000000u, { 0x00000000u }, { 0 }, 0, 0, gMeP31, 0, 0x0u },   // P12
    { TR_N(L"The Dropped Groceries"), 2, 380, -1, 0x0u, 0x00000000u, { 0x00000000u }, { 0 }, 0, 0, gMeP32, 0, 0x0u },   // P13
    { TR_N(L"The Mystery Smell"), 2, -1, -1, 0x0u, 0x00000000u, { 0x00000000u, 0x00000000u, 0x00000000u, 0x00000080u }, { 0, 0, 0, 0 }, 0, 0, gMeP33, 0, 0x0u },   // P14
    { TR_N(L"Pollen Day"), 2, -1, -1, 0x0u, 0x00000000u, { 0x00000080u }, { 0 }, 0, 0, gMeP34, 0, 0x0u },   // P15
    { TR_N(L"The Board Game Night"), 2, -1, -1, 0x8u, 0x00000000u, { 0x00000000u }, { 0 }, 0, 0, gMeP35, 0, 0x0u },   // P18
    { TR_N(L"Lost Tooth"), 2, 100, 220, 0x0u, 0x00000000u, { 0x00000000u }, { 0 }, 0, 0, gMeP36, 0, 0x1u },   // P19
    { TR_N(L"Fix-It Afternoon"), 2, 380, -1, 0x0u, 0x00000000u, { 0x00000000u, 0x00000000u, 0x00000000u }, { 0, 0, 0 }, 0, 0, gMeP37, 0, 0x4u },   // P20
    { TR_N(L"Pancake Sunday"), 2, 280, -1, 0x8u, 0x00000000u, { 0x00000000u }, { 0 }, 0, 0, gMeP38, 0, 0x0u },   // P21
    { TR_N(L"The Blanket Fort"), 2, 100, 280, 0x0u, 0x00000000u, { 0x00000000u, 0x00000000u }, { 0, 0 }, 0, 0, gMeP39, 0, 0x0u },   // P22
    { TR_N(L"Stargazing"), 2, 100, -1, 0x4u, 0x00000000u, { 0x00000000u }, { 0 }, 0, 0, gMeP40, 0, 0x0u },   // P23
    { TR_N(L"The Family Photo"), 2, -1, -1, 0x8u, 0x00000000u, { 0x00000000u }, { 0 }, 0, 0, gMeP41, 0, 0x0u },   // P24
    { TR_N(L"Grandma's Recipe Card"), 2, 380, -1, 0x0u, 0x00000000u, { 0x00000000u }, { 0 }, 0, 0, gMeP42, 0, 0x0u },   // P25
    { TR_N(L"Dance Party in the Kitchen"), 2, 200, -1, 0x8u, 0x00000000u, { 0x00000000u }, { 0 }, 0, 0, gMeP43, 0, 0x0u },   // P26
    { TR_N(L"The Handmade Card"), 1, 380, -1, 0x80u, 0x00000000u, { 0x00000000u }, { 0 }, 0, 0, gMeP44, 0, 0x0u },   // E21
    { TR_N(L"The Lost Tooth"), 2, 100, 220, 0x0u, 0x00000000u, { 0x00000000u, 0x00000000u }, { 0, 0 }, 0, 0, gMeP45, 0, 0x1u },   // P27
    { TR_N(L"Learning to Ride a Bike"), 2, 100, 280, 0x0u, 0x00000000u, { 0x00000000u }, { 0 }, 0, 0, gMeP46, 0, 0x0u },   // P28
    { TR_N(L"The First Day of School"), 2, 100, 220, 0x0u, 0x00000000u, { 0x00000000u }, { 0 }, 0, 0, gMeP47, 0, 0x0u },   // P29
    { TR_N(L"Sweet Sixteen"), 2, 320, 340, 0x0u, 0x00000000u, { 0x00000000u }, { 0 }, 0, 0, gMeP48, 0, 0x0u },   // P30
    { TR_N(L"The Driving Test"), 1, 320, 380, 0x0u, 0x00000000u, { 0x00000000u, 0x00000000u }, { 0, 0 }, 0, 0, gMeP49, 0, 0x0u },   // E22
    { TR_N(L"Graduation Day"), 2, 340, 380, 0x0u, 0x00000000u, { 0x00000000u }, { 0 }, 0, 0, gMeP50, 0, 0x0u },   // P31
    { TR_N(L"The Moving-Out Talk"), 2, 280, 380, 0x0u, 0x00000000u, { 0x00000000u }, { 0 }, 0, 0, gMeP51, 0, 0x0u },   // P32
    { TR_N(L"Anniversary Dinner"), 2, 380, -1, 0x208u, 0x00000000u, { 0x00000000u, 0x00000000u }, { 0, 0 }, 0, 0, gMeP52, 0, 0x0u },   // P33
    { TR_N(L"Growing Out of It"), 2, 120, 280, 0x0u, 0x00000000u, { 0x00000000u }, { 0 }, 0, 0, gMeP53, 0, 0x0u },   // P34
    { TR_N(L"Report Card Day"), 1, 100, 380, 0x0u, 0x00000000u, { 0x00000000u, 0x00000000u }, { 0, 0 }, 0, 0, gMeP54, 0, 0x0u },   // E23
    { TR_N(L"The Spelling Bee"), 2, 120, 280, 0x0u, 0x00000000u, { 0x00000000u, 0x00000000u }, { 0, 0 }, 0, 0, gMeP55, 0, 0x0u },   // P35
    { TR_N(L"Science Fair Ribbon"), 1, 120, 380, 0x0u, 0x02000000u, { 0x00000000u }, { 0 }, 0, 0, gMeP56, 0, 0x0u },   // E24
    { TR_N(L"The Big Game"), 2, 100, 380, 0x0u, 0x00000000u, { 0x00000000u, 0x00000000u }, { 0, 0 }, 0, 0, gMeP57, 0, 0x2u },   // P36
    { TR_N(L"The School Play"), 2, 100, 280, 0x0u, 0x00000000u, { 0x00000000u }, { 0 }, 0, 0, gMeP58, 0, 0x0u },   // P37
    { TR_N(L"Honor Roll"), 1, 280, 380, 0x0u, 0x00000000u, { 0x00000000u }, { 0 }, 0, 0, gMeP59, 0, 0x0u },   // E25
    { TR_N(L"Employee of the Month"), 1, 380, -1, 0x100u, 0x00000000u, { 0x00000000u }, { 0 }, 0, 0, gMeP60, 0, 0x0u },   // E26
    { TR_N(L"The Big Presentation"), 2, 380, -1, 0x180u, 0x00000000u, { 0x00000000u, 0x00000000u, 0x00000000u }, { 0, 0, 0 }, 0, 0, gMeP61, 0, 0x0u },   // P38
    { TR_N(L"Retirement Party at Work"), 1, 380, -1, 0x100u, 0x00000000u, { 0x00000000u, 0x00000000u }, { 0, 0 }, 0, 0, gMeP62, 0, 0x0u },   // E27
    { TR_N(L"First Paycheck"), 2, 280, 380, 0x0u, 0x00000000u, { 0x00000000u }, { 0 }, 0, 0, gMeP63, 0, 0x0u },   // P39
    { TR_N(L"A Thank-You From a Customer"), 1, 380, -1, 0x100u, 0x00000000u, { 0x00000000u }, { 0 }, 0, 0, gMeP64, 0, 0x0u },   // E28
    { TR_N(L"Why Do People Fall in Love?"), 2, 100, 220, 0x8u, 0x00000000u, { 0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u }, { 0, 0, 0, 0, 0, 0, 0, 0 }, 0, 0, gMeP65, 1, 0x0u },   // P40
    { TR_N(L"You're Invited!"), 1, 380, -1, 0x0u, 0x00000000u, { 0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u }, { 0, 0, 0, 0, 0 }, 0, 0, gMeP66, 1, 0x0u },   // E29
    { TR_N(L"The Name That Fits"), 2, 280, -1, 0x0u, 0x00000000u, { 0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u }, { 0, 0, 0, 0, 0, 0, 0, 0 }, 0, 1, gMeP67, 1, 0x0u },   // P41
    { TR_N(L"The Private Truth"), 2, 280, -1, 0x8u, 0x00000000u, { 0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u }, { 0, 0, 0, 0, 0, 0, 0, 0 }, 0, 0, gMeP68, 1, 0x0u },   // P42
    { TR_N(L"The Friend Who Needed Time"), 2, 280, -1, 0x0u, 0x00000000u, { 0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u }, { 0, 0, 0, 0, 0, 0, 0, 0 }, 0, 0, gMeP69, 1, 0x0u },   // P43
    { TR_N(L"The Parent Who Wanted to Understand"), 2, 380, -1, 0x80u, 0x00000000u, { 0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u }, { 0, 0, 0, 0, 0, 0, 0, 0 }, 0, 0, gMeP70, 1, 0x0u },   // P44
    { TR_N(L"A Name From the Family Tree"), 2, 280, -1, 0x0u, 0x00000000u, { 0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u }, { 0, 0, 0, 0 }, 0, 0, gMeP71, 1, 0x0u },   // P45
    { TR_N(L"A New Name at Last"), 2, 900, -1, 0x0u, 0x00000000u, { 0x00000000u, 0x00000000u, 0x00000000u }, { 0, 0, 0 }, 0, 1, gMeP72, 1, 0x0u },   // P46
    { TR_N(L"A New Name at Work"), 2, 380, -1, 0x100u, 0x00000000u, { 0x00000000u, 0x00000000u, 0x00000000u }, { 0, 0, 0 }, 0, 4, gMeP73, 1, 0x0u },   // P47
    { TR_N(L"Coming Out After All These Years"), 2, 900, -1, 0x8u, 0x00000000u, { 0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u }, { 0, 0, 0, 0 }, 0, 0, gMeP74, 1, 0x0u },   // P48
    { TR_N(L"Why Does Someone Have a New Name?"), 2, 100, 220, 0x0u, 0x00000000u, { 0x00000000u, 0x00000000u, 0x00000000u }, { 0, 0, 0 }, 0, 4, gMeP75, 1, 0x0u },   // P49
    { TR_N(L"The Couple and the New Name"), 2, 380, -1, 0x200u, 0x00000000u, { 0x00000000u, 0x00000000u, 0x00000000u }, { 0, 0, 0 }, 0, 3, gMeP76, 1, 0x0u },   // P50
    { TR_N(L"Happy Without Romance"), 2, 380, -1, 0x400u, 0x00000000u, { 0x00000000u, 0x00000000u, 0x00000000u }, { 0, 0, 0 }, 0, 0, gMeP77, 1, 0x0u },   // P51
    { TR_N(L"Every Color"), 2, 100, -1, 0x0u, 0x00000000u, { 0x00000000u, 0x00000000u, 0x00000000u }, { 0, 0, 0 }, 0, 0, gMeP78, 1, 0x0u },   // P52
    { TR_N(L"The Party Without Labels"), 2, 280, -1, 0x0u, 0x00000000u, { 0x00000000u, 0x00000000u, 0x00000000u }, { 0, 0, 0 }, 0, 0, gMeP79, 1, 0x0u },   // P53
    { TR_N(L"Families Day at the Library"), 1, 380, -1, 0x0u, 0x00000000u, { 0x00000000u, 0x00000000u, 0x00000000u }, { 0, 0, 0 }, 0, 0, gMeP80, 1, 0x0u },   // E30
    { TR_N(L"Chosen Family"), 2, 380, -1, 0x0u, 0x00000000u, { 0x00000000u, 0x00000000u, 0x00000000u }, { 0, 0, 0 }, 0, 0, gMeP81, 1, 0x0u },   // P54
    { TR_N(L"A Close Friend"), 2, 380, -1, 0x400u, 0x00000000u, { 0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u }, { 0, 0, 0, 0, 0, 0, 0, 0 }, 0, 0, gMeP82, 1, 0x0u },   // P55
    { TR_N(L"Still Sweethearts"), 2, 900, -1, 0x800u, 0x00000000u, { 0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u }, { 0, 0, 0, 0, 0, 0, 0, 0 }, 0, 0, gMeP83, 1, 0x0u },   // P56
    { TR_N(L"Renewing Their Vows"), 2, 380, -1, 0x800u, 0x00000000u, { 0x00000000u, 0x00000000u }, { 0, 0 }, 0, 0, gMeP84, 1, 0x0u },   // P57
    { TR_N(L"Family Day at School"), 2, 380, -1, 0x880u, 0x00000000u, { 0x00000000u, 0x00000000u, 0x00000000u }, { 0, 0, 0 }, 0, 0, gMeP85, 1, 0x0u },   // P58
    { TR_N(L"The Clothes That Felt Right"), 2, 280, -1, 0x0u, 0x00000000u, { 0x04000000u, 0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u }, { 5, 0, 0, 0, 0, 0, 0, 0 }, 0, 0, gMeP86, 1, 0x0u },   // P59
    { TR_N(L"A New Beginning at Seventeen"), 2, 340, 380, 0x0u, 0x00000000u, { 0x00000000u, 0x00000000u, 0x04000000u, 0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u }, { 0, 0, 5, 0, 0, 0, 0, 0 }, 0, 2, gMeP87, 1, 0x0u },   // P60
    { TR_N(L"A Different Look After All These Years"), 2, 900, -1, 0x0u, 0x00000000u, { 0x04000000u, 0x04000000u, 0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u }, { 5, 5, 0, 0, 0, 0, 0, 0 }, 0, 0, gMeP88, 1, 0x0u },   // P61
    { TR_N(L"The Person They Have Always Been"), 2, 380, -1, 0x8u, 0x00000000u, { 0x00000000u, 0x00000000u, 0x04000000u, 0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u }, { 0, 0, 5, 0, 0, 0, 0, 0 }, 0, 2, gMeP89, 1, 0x0u },   // P62
    { TR_N(L"Changing Together"), 2, 380, -1, 0x200u, 0x00000000u, { 0x04000000u, 0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u }, { 5, 0, 0, 0, 0, 0, 0, 0 }, 0, 0, gMeP90, 1, 0x0u },   // P63
    { TR_N(L"New to the Family, New Name"), 2, 380, -1, 0x200u, 0x00000000u, { 0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u, 0x00000000u }, { 0, 0, 0, 0, 0, 0, 0, 0 }, 0, 1, gMeP91, 1, 0x0u },   // P64
    { TR_N(L"A Bold New Hair Color"), 2, 280, -1, 0x0u, 0x00000000u, { 0x04000000u, 0x00000000u, 0x04000000u, 0x00000000u, 0x04000000u, 0x00000000u, 0x00000000u, 0x00000000u }, { 6, 0, 6, 0, 6, 0, 0, 0 }, 0, 0, gMeP92, 1, 0x0u },   // P65
};
// Each event's Id ('E' or 'P' << 8 | its number: E21, P41), the name a waiting e-mail's file keeps for it
// (event_mail.inc EvMailStored), never its place in this list, which an added event moves.
static const unsigned short kMeIds[ME_COUNT] = {
    0x4501, 0x4502, 0x4503, 0x4504, 0x4505, 0x4506, 0x4507, 0x4508, 0x4509, 0x450A, 0x450B, 0x450C,
    0x450D, 0x450E, 0x450F, 0x4510, 0x4511, 0x4512, 0x4513, 0x4514, 0x5001, 0x5002, 0x5003, 0x5004,
    0x5005, 0x5006, 0x5007, 0x5008, 0x5009, 0x500A, 0x500B, 0x500C, 0x500D, 0x500E, 0x500F, 0x5012,
    0x5013, 0x5014, 0x5015, 0x5016, 0x5017, 0x5018, 0x5019, 0x501A, 0x4515, 0x501B, 0x501C, 0x501D,
    0x501E, 0x4516, 0x501F, 0x5020, 0x5021, 0x5022, 0x4517, 0x5023, 0x4518, 0x5024, 0x5025, 0x4519,
    0x451A, 0x5026, 0x451B, 0x5027, 0x451C, 0x5028, 0x451D, 0x5029, 0x502A, 0x502B, 0x502C, 0x502D,
    0x502E, 0x502F, 0x5030, 0x5031, 0x5032, 0x5033, 0x5034, 0x5035, 0x451E, 0x5036, 0x5037, 0x5038,
    0x5039, 0x503A, 0x503B, 0x503C, 0x503D, 0x503E, 0x503F, 0x5040, 0x5041,
};
// {chosen}: the game's own first names (FIRST_NAMES), male then female, one comma list each as the game keeps
// them, and the longest one's letters.
enum { ME_CHOSEN_ROOM = 9 };
static const char *const kMeNames[2] = {
    "Ajax,Alex,Amaretto,Apollo,Archie,Arrow,Astro,Atom,Beamer,Bin,Bistro,Bit,Bluff,Boeing,Bonzo,Bono,Bosh,Bot,Buck,Bug,Buzz,Camino,Chad,Chip,Click,Cirrus,Colonel,Comet,Cosmo,Cooper,Crimson,Cursor,Cyber,Dante,Doc,Droopy,Duke,Dynamite,Epsilon,Excel,Flicker,Floppy,Font,Friday,Fulcrum,Garry,Gemini,Gigo,Glitch,Greco,Habit,Hacker,Hal,Harry,Havoc,Hippo,Hiro,Hobbit,Hobo,Homer,Hoot,Hopi,Hub,Hubby,Humph,Ice,Idol,Inch,Ink,Input,Jerry,Jester,Jet,Jumbo,Junior,Kel,Kita,Lagos,Legend,Leo,Lex,Limbo,Link,Logic,Login,Logo,Load,Loot,Loyal,Lucky,Lux,Kin,Kudos,Linux,Maestro,Metro,Micro,Macro,Mago,Malibu,Master,Max,Merlino,Moss,Nap,Nero,Nobel,Nomad,Nugget,Oslo,Omicron,Opus,Orbit,Otto,Peanut,Phantom,Piccolo,Ping,Pismo,Pod,Ponto,Pop,Rialto,Rio,Rudi,Sam,Saffron,Seven,Snap,Spider,Spot,Unix,Tech,Tiny,Toby,Token,Tom,Tonic,Tux,Typo,Uolle,Vector,Vulcano,Yodo,Yogi,Yuri,Wired,Zak,Zest,Ziggy,Zip,Zif,Zulu,",
    "Ada,Adware,Ata,Atlas,Adope,Alfa,Alina,Aspen,Asta,Atara,Aurora,Eudora,Eva,Babette,Baci,Basilia,Becky,Bib,Bitmap,Beta,Betty,Bijou,Bliss,Blondie,Bonny,Boots,Bubbles,Burca,Callie,Camden,Candy,Capadocia,Carrera,Chaka,City,Cocoa,Cookie,Corona,Dakota,Decibel,Decimal,Deb,Diskette,Dollar,Dora,Electra,Elsa,Emma,Etna,Evita,Fabula,Fate,Flash,Frau,Freckles,Gaga,Galatia,Gallia,Gemma,Geometry,Giga,Gipsi,Global,Happi,Icona,Inky,Iota,Java,Jet,Jpeg,Jura,Kaiser,Kara,Karma,Laila,Libra,Logica,Lola,Luna,Luce,Lutetia,Magica,Mafalda,Meteora,Mime,Montana,Mysti,Nappa,Odessa,Omega,Opali,Oriona,Pacifica,Pam,Pan,Papiri,Paprika,Pasha,Peni,Pepper,Peta,Pinki,Pixel,Pixie,Portal,Primary,Prisma,Proxy,Puma,Purple,Ribbons,Ro,Roxy,Rubella,Rupee,Rusty,Samba,Sampi,Siberia,Sigma,Skye,Smiley,Sonoma,Sprite,Spell,Stella,Star,Sumatra,Sunny,Taffy,Tilde,Tiny,Twinkle,Utopia,Vanilla,Vegas,Verona,Veronica,Vesta,Vista,Viva,Webby,Wifi,Wiki,Wizzy,Yotta,Zappa,Zebi,Zebra,Zest,Zia,Zodiac,Zoe,",
};
// The pronouns these events use (MeToken): the man's word and the woman's, each translated where it is
// put in. Only the ones used, so every word here is shown; the list ends with an empty row.
static const MeWord gMeWords[] = {
    { L"{he}", TR_N(L"he"), TR_N(L"she") },
    { L"{He}", TR_N(L"He"), TR_N(L"She") },
    { L"{his}", TR_N(L"his"), TR_N(L"her") },
    { L"{His}", TR_N(L"His"), TR_N(L"Her") },
    { L"{him}", TR_N(L"him"), TR_N(L"her") },
    { L"{Him}", TR_N(L"Him"), TR_N(L"Her") },
    { L"{himself}", TR_N(L"himself"), TR_N(L"herself") },
    { 0, 0, 0 },
};
// ---- More Events 2's mixers (the draft's Part B): each one's text is put together from these pools.
enum { MX_COUNT = 3, MX_TRIP = 0, MX_MILESTONE = 1, MX_NEWS = 2, MX_TRIP_PLACES = 16, MX_TRIP_PICKED = 2,
       MX_BITTERSWEET_ONE_IN = 4, MX_PROMOTE_ONE_IN = 5, MX_TRIP_HAPPINESS = 20, MX_TRIP_ENERGY = -10,
       MX_MILESTONE_PERSON = 15, MX_MILESTONE_EVERYONE = 5, MX_SCHOOL_HAPPINESS = 15, MX_WORK_HAPPINESS = 10,
       MX_WORK_MONEY_LOW = 25, MX_WORK_MONEY_HIGH = 75 };
enum { MX_FLAG_NAME = 1, MX_FLAG_WORK = 2, MX_FLAG_RAISE = 4 };
// the tags' bits (MX_TAGS): a place's, a milestone's or a piece of news' own; a line drawn with it
// needs every bit of its own tags to be among them (MxSuits)
//   0x1: overnight
//   0x2: stay
//   0x4: at
//   0x8: trip to
//   0x10: sandy
//   0x20: by car
//   0x40: shelf
//   0x80: plain souvenir
//   0x100: show how
//   0x200: learned
//   0x400: growing up
//   0x800: office news
// title, kind (1 Email Event, 2 Popup Event)
static const MxInfo gMixers[MX_COUNT] = {
    { TR_N(L"The Family Trip"), 2 },   // M01
    { TR_N(L"Milestone"), 2 },   // M02
    { TR_N(L"Good News From School / Work"), 1 },   // M03
};
// each line: its text, the Who's ages [low, high) in age units (-1: none), its filters, its flags,
// its tags
static const MxLine gMxTripTitles[] = {
    { TR_N(L"The Family Trip"), -1, -1, 0x00000000u, 0, 0x0u },
    { TR_N(L"Back From Vacation"), -1, -1, 0x00000000u, 0, 0x1u },
    { TR_N(L"Postcards From the {family}s"), -1, -1, 0x00000000u, 0, 0x1u },
    { TR_N(L"Home Again"), -1, -1, 0x00000000u, 0, 0x0u },
};
static const MxLine gMxTripOpenings[] = {
    { TR_N(L"The {family}s just got back from a long weekend at {DESTINATION}."), -1, -1, 0x00000000u, 0, 0x5u },
    { TR_N(L"The suitcases are finally unpacked after the family's trip to {DESTINATION}."), -1, -1, 0x00000000u, 0, 0x9u },
    { TR_N(L"{name} is still telling everyone about the family's trip to {DESTINATION}."), 100, -1, 0x00000000u, 0, 0x8u },
    { TR_N(L"Somebody brought half of {DESTINATION} home in their shoes, which is how you know it was a good trip."), -1, -1, 0x00000000u, 0, 0x10u },
    { TR_N(L"The {family}s are home from {DESTINATION}, and everyone has a story to tell."), -1, -1, 0x00000000u, 0, 0x0u },
};
static const MxLine gMxTripActs0[] = {
    { TR_N(L"They snorkeled over a reef full of fish the color of crayons."), -1, -1, 0x00000000u, 0, 0x0u },
    { TR_N(L"They swung in hammocks until nobody remembered what day it was."), -1, -1, 0x00000000u, 0, 0x0u },
    { TR_N(L"They took a little boat out and saw dolphins jumping right beside it."), -1, -1, 0x00000000u, 0, 0x0u },
    { TR_N(L"They learned to crack a coconut, eventually."), -1, -1, 0x00000000u, 0, 0x0u },
};
static const MxLine gMxTripActs1[] = {
    { TR_N(L"They went down the tallest slide three times, and screamed every time."), -1, -1, 0x00000000u, 0, 0x0u },
    { TR_N(L"They floated around the lazy river until their fingers wrinkled."), -1, -1, 0x00000000u, 0, 0x0u },
    { TR_N(L"They got splashed by the giant tipping bucket on purpose."), -1, -1, 0x00000000u, 0, 0x0u },
};
static const MxLine gMxTripActs2[] = {
    { TR_N(L"They skied down the bunny hill, then the next hill, then the bunny hill again."), -1, -1, 0x00000000u, 0, 0x0u },
    { TR_N(L"They had a snowball fight that ended in a truce and hot chocolate."), -1, -1, 0x00000000u, 0, 0x0u },
    { TR_N(L"They rode the chair lift and watched the whole valley go white."), -1, -1, 0x00000000u, 0, 0x0u },
};
static const MxLine gMxTripActs3[] = {
    { TR_N(L"They built a sandcastle with a moat, a drawbridge and a seagull guard."), -1, -1, 0x00000000u, 0, 0x0u },
    { TR_N(L"They chased the waves and let the waves chase them back."), -1, -1, 0x00000000u, 0, 0x0u },
    { TR_N(L"They found a crab that was clearly the boss of the whole beach."), -1, -1, 0x00000000u, 0, 0x0u },
};
static const MxLine gMxTripActs4[] = {
    { TR_N(L"They rode the roller coaster with their arms up the whole way."), -1, -1, 0x00000000u, 0, 0x0u },
    { TR_N(L"They won a giant stuffed banana at the ring toss."), -1, -1, 0x00000000u, 0, 0x0u },
    { TR_N(L"They watched the fireworks from the top of the Ferris wheel."), -1, -1, 0x00000000u, 0, 0x0u },
};
static const MxLine gMxTripActs5[] = {
    { TR_N(L"They watched the penguins waddle in a very serious line."), -1, -1, 0x00000000u, 0, 0x0u },
    { TR_N(L"They fed a giraffe, who had a very long, very purple tongue."), -1, -1, 0x00000000u, 0, 0x0u },
    { TR_N(L"They saw the lion yawn, which was the most exciting thing all day."), -1, -1, 0x00000000u, 0, 0x0u },
};
static const MxLine gMxTripActs6[] = {
    { TR_N(L"They went fishing and caught one fish, which they named and let go."), -1, -1, 0x01000000u, 0, 0x0u },
    { TR_N(L"They paddled a canoe in a circle for a while before they worked out the steering."), -1, -1, 0x00000000u, 0, 0x0u },
    { TR_N(L"They roasted marshmallows until the stars came out."), -1, -1, 0x00000000u, 0, 0x0u },
};
static const MxLine gMxTripActs7[] = {
    { TR_N(L"They saw a show with real singing and real dancing."), -1, -1, 0x00000000u, 0, 0x0u },
    { TR_N(L"They rode to the top of a tall building and looked down at the tiny cars."), -1, -1, 0x00000000u, 0, 0x0u },
    { TR_N(L"They ate at a tiny restaurant with a very big menu."), -1, -1, 0x00000000u, 0, 0x0u },
};
static const MxLine gMxTripActs8[] = {
    { TR_N(L"They hiked to a waterfall and felt the spray."), -1, -1, 0x00000000u, 0, 0x0u },
    { TR_N(L"They saw a herd of deer at sunrise."), -1, -1, 0x00000000u, 0, 0x0u },
    { TR_N(L"They camped in a tent and listened to the rain on the roof."), -1, -1, 0x00000000u, 0, 0x0u },
};
static const MxLine gMxTripActs9[] = {
    { TR_N(L"They collected eggs from the hens and only dropped one."), -1, -1, 0x00000000u, 0, 0x0u },
    { TR_N(L"They rode in the back of the hay wagon."), -1, -1, 0x00000000u, 0, 0x0u },
    { TR_N(L"They picked strawberries and ate about as many as they picked."), -1, -1, 0x00000000u, 0, 0x0u },
};
static const MxLine gMxTripActs10[] = {
    { TR_N(L"They pitched a tent by a creek and listened to it all night."), -1, -1, 0x00000000u, 0, 0x0u },
    { TR_N(L"They told stories around the campfire until the fire was just glowing."), -1, -1, 0x00000000u, 0, 0x0u },
    { TR_N(L"They made s'mores, and some of the marshmallows survived."), -1, -1, 0x00000000u, 0, 0x0u },
};
static const MxLine gMxTripActs11[] = {
    { TR_N(L"They walked through a glass tunnel with sharks swimming overhead."), -1, -1, 0x00200000u, 0, 0x0u },
    { TR_N(L"They touched a starfish in the touch pool, very gently."), -1, -1, 0x00000000u, 0, 0x0u },
    { TR_N(L"They watched the jellyfish glow in the dark room for a long, quiet time."), -1, -1, 0x00000000u, 0, 0x0u },
};
static const MxLine gMxTripActs12[] = {
    { TR_N(L"They sang every song on the radio, including the ads."), -1, -1, 0x00000000u, 0, 0x0u },
    { TR_N(L"They stopped at the world's second-largest ball of yarn."), -1, -1, 0x00000000u, 0, 0x0u },
    { TR_N(L"They ate at a diner with pie the size of a hubcap."), -1, -1, 0x00000000u, 0, 0x0u },
};
static const MxLine gMxTripActs13[] = {
    { TR_N(L"They climbed a spiral staircase all the way to the top of a tower."), -1, -1, 0x00000000u, 0, 0x0u },
    { TR_N(L"They walked along the old stone walls and looked out over the hills."), -1, -1, 0x00000000u, 0, 0x0u },
    { TR_N(L"They watched knights in armor put on a show."), -1, -1, 0x00000000u, 0, 0x0u },
};
static const MxLine gMxTripActs14[] = {
    { TR_N(L"They watched the sun set over the ocean from the top deck."), -1, -1, 0x00000000u, 0, 0x0u },
    { TR_N(L"They swam in a pool in the middle of the sea."), -1, -1, 0x00000000u, 0, 0x0u },
    { TR_N(L"They ate at a buffet so long you could not see the end of it."), -1, -1, 0x00000000u, 0, 0x0u },
};
static const MxLine gMxTripActs15[] = {
    { TR_N(L"They hiked along a red rock trail and saw a lizard doing push-ups."), -1, -1, 0x00000000u, 0, 0x0u },
    { TR_N(L"They watched the sunset turn the whole canyon orange."), -1, -1, 0x00000000u, 0, 0x0u },
    { TR_N(L"They saw more stars than they knew existed."), -1, -1, 0x00000000u, 0, 0x0u },
};
// the place, its price in dollars, its own filters, its activities, its funny line (with its Who's ages),
// its souvenir, its tags
static const MxPlace gMxTripPlaces[MX_TRIP_PLACES] = {
    { TR_N(L"a tropical island"), 500, 0x00200000u, 4, gMxTripActs0,
      { TR_N(L"{name} tried to bring a coconut home in a carry-on bag. Airport security had questions."), 100, -1, 0x00000000u, 0, 0x0u },
      TR_N(L"seashell that still smells like the sea"), 0xDFu },
    { TR_N(L"a water park"), 150, 0x00200000u, 3, gMxTripActs1,
      { TR_N(L"{name} lost a flip-flop in the wave pool. The wave pool kept it."), 100, -1, 0x00000000u, 0, 0x0u },
      TR_N(L"photo of everyone mid-scream on the big slide"), 0xECu },
    { TR_N(L"a mountain ski resort"), 400, 0x00000000u, 3, gMxTripActs2,
      { TR_N(L"{name} spent the first hour sitting down in the snow more than skiing. By the last day, {he} was the one teaching."), 100, -1, 0x00000000u, 0, 0x0u },
      TR_N(L"little wooden skier for the windowsill"), 0xAFu },
    { TR_N(L"the beach"), 150, 0x00200000u, 3, gMxTripActs3,
      { TR_N(L"A seagull stole {name}'s sandwich and did not say sorry."), -1, -1, 0x00000000u, 0, 0x0u },
      TR_N(L"jar of sand with one very small shell in it"), 0xFFu },
    { TR_N(L"an amusement park"), 200, 0x00000000u, 3, gMxTripActs4,
      { TR_N(L"{name} went on the spinning teacups four times and walked in a curve for the rest of the afternoon."), 100, -1, 0x00000000u, 0, 0x0u },
      TR_N(L"giant stuffed banana, which now has its own chair"), 0x2Cu },
    { TR_N(L"the zoo"), 100, 0x00000000u, 3, gMxTripActs5,
      { TR_N(L"A goat at the petting zoo ate the corner of the map. They found the exit anyway."), -1, -1, 0x00000000u, 0, 0x0u },
      TR_N(L"plush penguin named \"Sir Waddles\""), 0xECu },
    { TR_N(L"a lake cabin"), 200, 0x00200000u, 3, gMxTripActs6,
      { TR_N(L"{name} swears {he} saw a moose. Nobody else did. The moose has been getting bigger in every retelling."), 100, -1, 0x00000000u, 0, 0x0u },
      TR_N(L"smooth flat stone for skipping \"next time\""), 0xEFu },
    { TR_N(L"the big city"), 300, 0x00000000u, 3, gMxTripActs7,
      { TR_N(L"{name} waved at a statue for a full minute before realizing it was a statue."), 100, -1, 0x00000000u, 0, 0x0u },
      TR_N(L"snow globe of a city where it never snows"), 0xEBu },
    { TR_N(L"a national park"), 150, 0x00000000u, 3, gMxTripActs8,
      { TR_N(L"{name} put the tent up backwards. It still worked."), 200, -1, 0x00000000u, 0, 0x0u },
      TR_N(L"patch for {name}'s backpack"), 0xBFu },
    { TR_N(L"Grandma and Grandpa's farm"), 100, 0x00000000u, 3, gMxTripActs9,
      { TR_N(L"The rooster woke everyone at five every morning. {name} has opinions about the rooster."), 100, -1, 0x00000000u, 0, 0x0u },
      TR_N(L"jar of Grandma's strawberry jam"), 0xFFu },
    { TR_N(L"a camping trip"), 100, 0x00000000u, 3, gMxTripActs10,
      { TR_N(L"{name} heard \"a bear\" outside the tent. It was a raccoon. It was a very confident raccoon."), 100, -1, 0x00000000u, 0, 0x0u },
      TR_N(L"pine cone that now lives on the kitchen table"), 0xA3u },
    { TR_N(L"the aquarium"), 100, 0x00000000u, 3, gMxTripActs11,
      { TR_N(L"An octopus stared at {name} for five whole minutes. {name} blinked first."), -1, -1, 0x00000000u, 0, 0x0u },
      TR_N(L"little plush octopus"), 0xECu },
    { TR_N(L"a road trip"), 200, 0x00000000u, 3, gMxTripActs12,
      { TR_N(L"{name} asked \"are we there yet?\" forty-one times. Someone counted."), 100, -1, 0x00000000u, 0, 0x0u },
      TR_N(L"fridge magnet from every town they drove through"), 0x21u },
    { TR_N(L"a castle tour"), 350, 0x00000000u, 3, gMxTripActs13,
      { TR_N(L"{name} tried on a knight's helmet and could not see where {he} was going for a while."), 100, -1, 0x00000000u, 0, 0x0u },
      TR_N(L"tiny wooden shield with the family's initial on it"), 0xE1u },
    { TR_N(L"a cruise"), 500, 0x00200000u, 3, gMxTripActs14,
      { TR_N(L"{name} got lost on the ship twice. It is a very big ship."), 100, -1, 0x00000000u, 0, 0x0u },
      TR_N(L"photo with the captain, who was very patient"), 0x3u },
    { TR_N(L"the desert canyon"), 250, 0x00000000u, 3, gMxTripActs15,
      { TR_N(L"{name} shouted into the canyon. The canyon shouted back. {name} shouted back at the canyon for a while."), 100, -1, 0x00000000u, 0, 0x0u },
      TR_N(L"little bottle of colored sand"), 0xFFu },
};
static const MxLine gMxTripNice[] = {
    { TR_N(L"Everyone agrees it was the best trip ever, at least until the next one."), -1, -1, 0x00000000u, 0, 0x0u },
    { TR_N(L"The photos are on the fridge, and the {SOUVENIR} is on the shelf."), -1, -1, 0x00000000u, 0, 0x40u },
    { TR_N(L"Now the family is planning where to go next year."), -1, -1, 0x00000000u, 0, 0x0u },
};
static const MxLine gMxTripBitter[] = {
    { TR_N(L"On the last night, {name} said {he} wished they could stay forever. The {SOUVENIR} will have to do."), 100, -1, 0x00000000u, 0, 0x82u },
    { TR_N(L"It went by too fast, the way the best trips do."), -1, -1, 0x00000000u, 0, 0x0u },
    { TR_N(L"{name} fell asleep in the car on the way home, smiling. Ordinary life was waiting, and that's all right too."), -1, -1, 0x00000000u, 0, 0x20u },
};
static const MxLine gMxMsLines[] = {
    { TR_N(L"tied {his} shoes all by {himself}"), 100, 220, 0x00000000u, 0, 0x700u },
    { TR_N(L"read a whole chapter book out loud"), 100, 220, 0x00000000u, 0, 0x700u },
    { TR_N(L"learned to swim without the floaties"), 100, 280, 0x00200000u, 0, 0x700u },
    { TR_N(L"wrote {his} first poem (it rhymes \"cat\" with \"cat\")"), 120, 280, 0x00000000u, 0, 0x600u },
    { TR_N(L"got {his} first job interview"), 280, 380, 0x00000000u, 0, 0x400u },
    { TR_N(L"cooked the whole family dinner, start to finish"), 280, 380, 0x00000000u, 0, 0x700u },
    { TR_N(L"finished a marathon"), 380, -1, 0x00000000u, 0, 0x0u },
    { TR_N(L"finally finished the puzzle that has been on the table since spring"), 380, -1, 0x00000000u, 0, 0x0u },
};
static const MxLine gMxMsOpenings[] = {
    { TR_N(L"Big news in the {family} house:"), -1, -1, 0x00000000u, 1, 0x0u },
    { TR_N(L"Today, {name}"), -1, -1, 0x00000000u, 0, 0x0u },
    { TR_N(L"Everyone stop what you're doing:"), -1, -1, 0x00000000u, 1, 0x0u },
};
static const MxLine gMxMsReactions[] = {
    { TR_N(L"The family cheered loud enough to scare the neighbor's cat."), -1, -1, 0x00000000u, 0, 0x0u },
    { TR_N(L"There was a small parade down the hallway."), -1, -1, 0x00000000u, 0, 0x0u },
    { TR_N(L"{name} has been asked to show everyone how {he} did it, three times."), -1, -1, 0x00000000u, 0, 0x100u },
};
static const MxLine gMxMsNice[] = {
    { TR_N(L"It went on the calendar in red."), -1, -1, 0x00000000u, 0, 0x0u },
    { TR_N(L"Tonight's dessert is in {name}'s honor."), -1, -1, 0x00000000u, 0, 0x0u },
};
static const MxLine gMxMsBitter[] = {
    { TR_N(L"It feels like yesterday {he} couldn't do it at all."), -1, -1, 0x00000000u, 0, 0x200u },
    { TR_N(L"Everybody is growing up a little too fast around here."), -1, -1, 0x00000000u, 0, 0x400u },
};
static const MxLine gMxNewsSubjects[] = {
    { TR_N(L"Good News!"), -1, -1, 0x00000000u, 0, 0x0u },
    { TR_N(L"Congratulations"), -1, -1, 0x00000000u, 0, 0x0u },
    { TR_N(L"We Wanted You to Know"), -1, -1, 0x00000000u, 0, 0x0u },
};
static const MxLine gMxNewsLines[] = {
    { TR_N(L"got a gold star for kindness"), 100, 280, 0x00000000u, 0, 0x0u },
    { TR_N(L"won the class art contest"), 100, 380, 0x00000000u, 0, 0x0u },
    { TR_N(L"read the most books in the class this month"), 100, 380, 0x00000000u, 0, 0x0u },
    { TR_N(L"helped a new student find {his} way around all week"), 100, 380, 0x00000000u, 0, 0x0u },
    { TR_N(L"was chosen to read the morning announcements"), 100, 380, 0x00000000u, 0, 0x0u },
    { TR_N(L"finished a big project early"), 380, -1, 0x00000000u, 2, 0x800u },
    { TR_N(L"trained the new hire, who says {name} is \"the best\""), 380, -1, 0x00000000u, 2, 0x800u },
    { TR_N(L"was thanked by the boss in front of everyone"), 380, -1, 0x00000000u, 2, 0x800u },
    { TR_N(L"fixed something nobody else could fix"), 380, -1, 0x00000000u, 2, 0x800u },
    { TR_N(L"got a raise"), 380, -1, 0x00000000u, 6, 0x0u },
};
static const MxLine gMxNewsSignatures[] = {
    { TR_N(L"- {name}'s teacher"), -1, -1, 0x00000000u, 0, 0x0u },
    { TR_N(L"- the Principal's office"), -1, -1, 0x00000000u, 0, 0x0u },
    { TR_N(L"- your manager"), -1, -1, 0x00000000u, 2, 0x0u },
    { TR_N(L"- everyone at the office"), -1, -1, 0x00000000u, 2, 0x800u },
};
