import { createHash } from "node:crypto";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";

// Public enum identifiers only, not vendor artwork or implementation. See docs/sdk-presentation.md.
const names = `
Aarch64 AddPerson Adonisjs Aftereffects Airplane AirplaneFilled AirplaneLanding AirplaneTakeoff Airpods Akka Alarm
AlarmRinging Algolia AlignCentre AlignLeft AlignRight Alpinejs Amazonwebservices AmericanFootball Anaconda Anchor
Android Androidstudio Angular Angularjs Angularmaterial Ansible Antdesign Apache Apacheairflow Apachekafka
Apachespark Apl AppWindow AppWindowGrid2x2 AppWindowGrid3x3 AppWindowList AppWindowSidebarLeft
AppWindowSidebarRight Appcelerator Apple Appwrite Archlinux Arduino Argocd ArrowClockwise ArrowCounterClockwise
ArrowDown ArrowDownCircle ArrowDownCircleFilled ArrowLeft ArrowLeftCircle ArrowLeftCircleFilled ArrowNe ArrowRight
ArrowRightCircle ArrowRightCircleFilled ArrowUp ArrowUpCircle ArrowUpCircleFilled ArrowsContract ArrowsExpand Astro
AtSymbol Atom Awk Axios Azure Azuredevops Azuresqldatabase Babel Backbonejs Ballerina Bamboo BandAid BankNote
BarChart BarCode Bash BathTub Battery BatteryCharging BatteryDisabled Beats Behance Bell BellDisabled Bike
Binoculars Bird Bitbucket BlankDocument Blazor Blender Bluetooth Boat Bold Bolt BoltDisabled Book Bookmark
Bootstrap Bower Box Browserstack Brush Bubble Bug Building BulletPoints BullsEye BullsEyeMissed Bulma Bun Buoy C
Cairo Cakephp Calculator Calendar Camera Canva Capacitor Car Carbon Carousel Cart Cassandra Cd Center Centos Ceylon
Check CheckCircle CheckList CheckRosette Checkmark ChessPiece ChevronDown ChevronDownSmall ChevronLeft
ChevronLeftSmall ChevronRight ChevronRightSmall ChevronUp ChevronUpDown ChevronUpSmall Chrome Circle CircleDisabled
CircleEllipsis CircleFilled CircleProgress CircleProgress100 CircleProgress25 CircleProgress50 CircleProgress75
Circleci Clarity Claude ClearFormatting Clion Clipboard Clock Clojure Clojurescript Cloud CloudLightning CloudRain
CloudSnow CloudSun Cloudflare Cloudflareworkers Cmake Code CodeBlock Codeac Codecov Codeigniter Codepen
Coffeescript Cog Coin Coins CommandSymbol Compass Composer ComputerChip Confluence Consul Contao Contrast
CopyClipboard Corejs Cosmosdb Couchbase Couchdb Cplusplus CreditCard CricketBall Crop Crown Crypto Crystal Csharp
Css3 Cucumber Cypressio D3js Dart Datagrip Dataspell Dbeaver Debian Deepseek DeleteDocument Denojs Desktop Devices
Devicon Digitalocean Discord Discordjs Django Djangorest Dna Docker Doctrine Document Dot DotNet Dotnetcore
Download Dreamweaver Droplets Dropwizard Drupal Duplicate Dynamodb Eclipse Ecto EditShape Eject Elasticsearch
Electron Eleventy Elixir Ellipsis EllipsisVertical Elm Emacs Embeddedc Ember Emoji EmojiSad EnterKey Envelope Envoy
Eraser Erlang Eslint ExclamationMark Exclamationmark Exclamationmark2 Exclamationmark3 Express Eye EyeDisabled
EyeDropper EyeSlash Facebook Fastapi Fastify Faunadb Feathersjs Fedora Female Figma Filezilla FilmStrip Filter
Finder Fingerprint Firebase Firefox Flag Flask FloatingWindow Flutter Folder Footprints Fortran Forward
ForwardFilled Foundation FountainTip Framermotion Framework7 Fsharp FullSignal Fullscreen GameController Gatling
Gatsby Gauge Gazebo Gcc Gear Gemini Gemma Gentoo Geopin Germ Ghost Gift Gimp Git Gitbook Github Githubactions
Githubcodespaces Gitlab Gitpod Gitter Glasses Globe Globe01 Go Goal Godot Goland Google Googlecloud Gradle Grafana
Grails Graphql Groovy Grpc Grunt Gulp Hadoop Hammer Handlebars HardDrive Hardhat Harvester Hashtag Haskell Haxe
Heading Headphones Heart HeartDisabled Heartbeat Helm Heroku Hibernate Highlight Homebrew Hourglass House Html5
Hugo Humidity Ie10 Ifttt Illustrator Image Important Important01 Influxdb Info Info01 Inkscape Insomnia Intellij
Ionic Italics Jaegertracing Jamstack Jasmine Java Javascript Jeet Jekyll Jenkins Jest Jetbrains Jetpackcompose Jira
Jiraalign Jquery Json Jule Julia Junit Jupyter K3os K3s K6 Kaggle Karatelabs Karma Kdeneon Keras Key Keyboard
KeyboardShift Kibana Knexjs Knockout Kotlin Krakenjs Ktor Kubernetes Labview Laravel Latex Layers Leaderboard Leaf
Less LevelMeter LightBulb LightBulbOff LineChart Link Linkedin Linux Liquibase List Livestream Livestream01
LivestreamDisabled LivestreamDisabled01 Livewire Llava Llvm Lock LockDisabled LockUnlocked Lodash Logout Logstash
Lorry Lowercase Lua Lumen Magento MagnifyingGlass Male Map Mariadb Markdown Mask Materializecss Materialui Matlab
Matplotlib Maven Maximize Maya MedicalSupport Megaphone MemoryChip MemoryStick Message Meteor Microphone
MicrophoneDisabled Microsoftsqlserver Minimize Minitab Minus MinusCircle MinusCircleFilled Mistral Mithril Mobile
Mobx Mocha Modx Moleculer Mongodb Mongoose Monitor Moodle Moon MoonDown MoonUp Moonrise Mountain Mouse Move Msdos
Mug MugSteam Multiply Music Mysql Nano Neo4j Neovim Nestjs Netlify Network Networkx NewDocument NewFolder Nextjs
Nginx Ngrx Nhibernate Nim Nimble Nixos Nodejs Nodemon Nodewebkit Nomad Norg Notion Npm Nuget NumberList Numpy Nuxtjs
Oauth Objectivec Ocaml Ohmyzsh Okta Ollama Omnicast Openai Openal Openapi Opencl Opencv Opengl Openstack Opensuse
Opentelemetry Opera OptionSymbol Oracle Ory Overview P5js Packer Pandas Paperclip Paragraph Patch Pause PauseFilled
Pencil Perl Person PersonCircle PersonLines Pfsense Phalcon Phoenix Phone PhoneRinging Photonengine Photoshop Php
Phpstorm PieChart Pill Pin PinDisabled Play PlayFilled Playwright Plotly Plug Plus PlusCircle PlusCircleFilled
PlusMinusDivideMultiply PlusSquare PlusTopRightSquare Pnpm Podman Poetry Polygon Portainer Postcss Postgresql
Postman Power Powershell Premierepro Print Prisma Processing Prolog Prometheus Protractor Pulsar Pulumi Puppeteer
Purescript Putty Pycharm Pypi Pyscript Pytest Python Pytorch Qodana Qt Quarkus Quasar QuestionMark QuestionMarkCircle
Quicklink QuotationMarks QuoteBlock Qwen Qwik R Rabbitmq Racket Rails Railway Raindrop Rancher Raspberrypi Raycast
RaycastLogoNeg RaycastLogoPos Reach React Reactbootstrap Reactnavigation Reactrouter Readthedocs Realm Receipt Rect
Redhat Redis Redo Redux RemovePerson Renpy Repeat Replace ReplaceOne Replit Reply Rewind RewindFilled Rider Rocket
Rocksdb Rockylinux Rollup Ros Rosette RotateAntiClockwise RotateClockwise Rspec Rss Rstudio Ruby Rubymine Ruler Rust
Rxjs Safari Salesforce Sanity Sass SaveDocument Scala Scalingo Scikitlearn Screenshot Sdl Selenium Sema Sentry
Sequelize Shield Shield01 Shopware ShortParagraph Shotgrid Shuffle Sidebar Signal0 Signal1 Signal2 Signal3 Sketch
Slack Snippets Snowflake SoccerBall Socketio Solidity Solidjs Sonarqube Sourcetree SpaceKey Spack Speaker
SpeakerArrowDown SpeakerArrowUp SpeakerDown SpeakerHigh SpeakerLow SpeakerOff SpeakerOn SpeakerSlash SpeakerUp
SpeechBubble SpeechBubbleActive SpeechBubbleImportant Splunk Spring Spss Spyder Sqlalchemy Sqldeveloper Sqlite
SquareEllipsis Ssh StackedBars1 StackedBars2 StackedBars3 StackedBars4 Stackoverflow Star StarCircle StarDisabled
Stars Stata Stop StopFilled Stopwatch Store Storybook Streamlit StrikeThrough Stylus Subversion Sun Sunrise
Supabase Svelte Swagger Swatch Swift Swiper Switch SwitchWindows Symfony Syringe TabKey Tack TackDisabled Tag
Tailwindcss Tauri Temperature TennisBall Tensorflow Terminal Terraform Tex Text TextCursor TextDocument TextInput
TextSelection Thealgorithms Threedsmax Threejs ThumbsDown ThumbsDownFilled ThumbsUp ThumbsUpFilled Ticket Titaniumsdk
Tomcat Torch Tortoisegit Towergit Traefikmesh Traefikproxy Train Trash Travis Tray Tree Trello Trophy Trpc Twenty
Twitter TwoArrowsClockwise TwoPeople Typescript Typo3 Ubuntu Umbrella Underline Undo Unifiedmodelinglanguage Unity
Unix Unrealengine Upload Uppercase Uwsgi V8 Vagrant Vala Vault Vercel Vertx Vicinae Video VideoDisabled Vim
Visualbasic Visualstudio Vite Vitejs Vitess Vitest Vscode Vsphere Vuejs Vuestorefront Vuetify Vyper Wallet Wand Warning
Wasm Waveform Webflow Weblate Webpack Webstorm Weights Wifi WifiDisabled Wind Window Windows11 Windows8 Windsock
Woocommerce Wordpress WrenchScrewdriver WristWatch XMarkCircle XMarkCircleFilled XMarkCircleHalfDash
XMarkTopRightSquare Xamarin Xcode Xd Xmark XmarkCircle Xml Yaml Yarn Yii Yugabytedb Yunohost Zend Zendesk Zig
`
  .trim()
  .split(/\s+/);
names.push(...Array.from({ length: 100 }, (_, n) => `Number${String(n).padStart(2, "0")}`));
export const Icon = Object.freeze(Object.fromEntries(names.map((name) => [name, name])));
export const Color = Object.freeze({
  Blue: "#3b82f6",
  Green: "#22c55e",
  Magenta: "#ec4899",
  Orange: "#f97316",
  Purple: "#a855f7",
  Red: "#ef4444",
  Yellow: "#eab308",
  PrimaryText: "#f5f5f5",
  SecondaryText: "#a3a3a3",
});
export const Image = Object.freeze({ Mask: Object.freeze({ Circle: "circle", RoundedRectangle: "roundedRectangle" }) });
const MAX_BYTES = 2 * 1024 * 1024;
const MAX_FILES = 2048;
let settings = {
  assetsPath: process.cwd(),
  cacheDir: path.join(os.tmpdir(), `x-cast-${process.getuid?.() ?? "user"}`),
};

export function configurePresentation(options = {}) {
  for (const key of Object.keys(options)) {
    if (!Object.hasOwn(settings, key) || typeof options[key] !== "string" || !path.isAbsolute(options[key])) {
      throw new TypeError("Presentation settings require absolute assetsPath/cacheDir paths");
    }
  }
  settings = { ...settings, ...options };
}

const entities = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&apos;" };
const xml = (value) => String(value).replace(/[&<>"']/g, (c) => entities[c]);
const circle = '<circle cx="12" cy="12" r="9"/>';
const check = '<path d="m6 12 4 4 8-9"/>';
const star = '<path d="m12 2 3 6 7 1-5 5 1 7-6-3-6 3 1-7-5-5 7-1Z"/>';
const copy = '<rect x="8" y="7" width="12" height="14" rx="2"/><path d="M15 7V3H3v14h5"/>';
const drawings = {
  Star: star,
  StarDisabled: `${star}<path d="m2 2 20 20"/>`,
  Stars: `${star}<path d="M20 1v4m-2-2h4"/>`,
  Emoji: `${circle}<path d="M7 14q5 6 10 0M8 8v1m8-1v1"/>`,
  CopyClipboard: copy,
  Clipboard: copy,
  Duplicate: copy,
  Check: check,
  Checkmark: check,
  CheckCircle: circle + check,
  XMarkCircle: `${circle}<path d="m8 8 8 8m0-8-8 8"/>`,
  Plus: '<path d="M12 3v18M3 12h18"/>',
  Minus: '<path d="M3 12h18"/>',
  Circle: circle,
  CircleFilled: '<circle cx="12" cy="12" r="9" fill="currentColor"/>',
  Trash: '<path d="M3 6h18M9 6V3h6v3M5 6l1 15h12l1-15M10 10v7m4-7v7"/>',
  Folder: '<path d="M2 6h8l2 3h10v12H2Z"/>',
  BlankDocument: '<path d="M5 2h10l4 4v16H5ZM15 2v5h4M8 12h8m-8 4h8"/>',
  Terminal: '<rect x="2" y="3" width="20" height="18" rx="2"/><path d="m6 8 4 4-4 4m7 0h5"/>',
  Clock: `${circle}<path d="M12 5v7l5 3"/>`,
  Eye: '<path d="M2 12q10-16 20 0-10 16-20 0Z"/><circle cx="12" cy="12" r="3"/>',
  Lock: '<rect x="5" y="10" width="14" height="12" rx="2"/><path d="M8 10V6a4 4 0 0 1 8 0v4M12 15v3"/>',
  Person: '<circle cx="12" cy="6" r="4"/><path d="M3 22v-3a9 9 0 0 1 18 0v3Z"/>',
  MagnifyingGlass: '<circle cx="10" cy="10" r="7"/><path d="m15 15 7 7"/>',
  Play: '<path d="m6 3 16 9-16 9Z"/>',
  Pause: '<path d="M8 3v18M16 3v18"/>',
  Stop: '<rect x="4" y="4" width="16" height="16"/>',
  Warning: '<path d="m12 2 10 19H2ZM12 8v6m0 3v1"/>',
  Globe01: `${circle}<ellipse cx="12" cy="12" rx="4" ry="9"/><path d="M3 12h18"/>`,
  AppWindow: '<rect x="2" y="3" width="20" height="18" rx="2"/><path d="M2 8h20M5 5h1m2 0h1"/>',
  ArrowClockwise: '<path d="M20 9a9 9 0 1 0 0 7M20 2v7h-7"/>',
  ArrowRight: '<path d="M2 12h20m-8-8 8 8-8 8"/>',
  Download: '<path d="M12 2v14m-6-6 6 6 6-6M3 17v5h18v-5"/>',
  Upload: '<path d="M12 16V2m-6 6 6-6 6 6M3 17v5h18v-5"/>',
  Pencil: '<path d="m3 16 13-13 5 5L8 21H3Zm10-10 5 5M3 16l5 5"/>',
  Cog: '<path d="m9 2-1 4-4 1-2 5 3 3v5l5 2 3-3 5 1 4-4-2-4 1-5-5-2-3 2Z"/><circle cx="12" cy="12" r="3"/>',
};
const aliases = { Gear: "Cog", Globe: "Globe01", Window: "AppWindow", Document: "BlankDocument" };
const glyphs = { Star: "\uf005", CopyClipboard: "\uf0c5", Folder: "\uf07b", Terminal: "\uf120", Trash: "\uf1f8" };

function readBounded(filename, limit = MAX_BYTES) {
  const fd = fs.openSync(filename, fs.constants.O_RDONLY | fs.constants.O_NOFOLLOW | fs.constants.O_NONBLOCK);
  try {
    if (!fs.fstatSync(fd).isFile()) throw new Error("Icon must be a regular file");
    const bytes = Buffer.alloc(limit + 1);
    let length = 0;
    while (length < bytes.length) {
      const count = fs.readSync(fd, bytes, length, bytes.length - length, null);
      if (!count) break;
      length += count;
    }
    if (length > limit) throw new RangeError("Icon exceeds size limit");
    return bytes.subarray(0, length);
  } finally {
    fs.closeSync(fd);
  }
}

function cache(svg) {
  if (Buffer.byteLength(svg) > MAX_BYTES * 2) throw new RangeError("Generated icon exceeds size limit");
  const directory = path.join(settings.cacheDir, "sdk-presentation-v1");
  fs.mkdirSync(directory, { recursive: true, mode: 0o700 });
  const stat = fs.lstatSync(directory);
  if (!stat.isDirectory() || stat.isSymbolicLink() || (process.getuid && stat.uid !== process.getuid())) {
    throw new Error("Unsafe presentation cache directory");
  }
  fs.chmodSync(directory, 0o700);
  const filename = path.join(directory, `${createHash("sha256").update(svg).digest("hex")}.svg`);
  try {
    const fd = fs.openSync(filename, fs.constants.O_WRONLY | fs.constants.O_CREAT | fs.constants.O_EXCL, 0o600);
    try {
      if (fs.readdirSync(directory).length > MAX_FILES) throw new RangeError("Presentation cache limit reached");
      fs.writeFileSync(fd, svg);
    } catch (error) {
      fs.unlinkSync(filename);
      throw error;
    } finally {
      fs.closeSync(fd);
    }
  } catch (error) {
    if (error.code !== "EEXIST") throw error;
    const existing = fs.lstatSync(filename);
    if (
      !existing.isFile() ||
      existing.isSymbolicLink() ||
      existing.size > MAX_BYTES * 2 ||
      readBounded(filename, MAX_BYTES * 2).toString() !== svg
    ) {
      throw new Error("Unsafe presentation cache entry");
    }
  }
  return filename;
}

function asset(source) {
  if (/^[a-z][\w+.-]*:/i.test(source)) throw new Error("Remote icons and URI schemes are unsupported");
  const relative = !path.isAbsolute(source);
  if (relative && source.split(/[\\/]/).includes("..")) throw new Error("Icon asset traversal is forbidden");
  const root = relative ? fs.realpathSync(settings.assetsPath) : "/";
  const filename = fs.realpathSync(relative ? path.resolve(root, source) : source);
  if (relative && (path.relative(root, filename).startsWith("..") || path.isAbsolute(path.relative(root, filename)))) {
    throw new Error("Icon asset escapes assetsPath");
  }
  const stat = fs.statSync(filename);
  if (!stat.isFile() || stat.size > MAX_BYTES) throw new Error("Icon asset must be a regular file <= 2 MiB");
  if (!/\.(svg|png|jpe?g|gif|webp)$/i.test(filename)) throw new Error("Unsupported icon asset format");
  return filename;
}

export function resolveIcon(input) {
  const descriptor = typeof input === "object" && input !== null;
  if (descriptor && Object.keys(input).some((key) => !["source", "tintColor", "mask"].includes(key))) {
    throw new Error("Unsupported image descriptor field");
  }
  const source = descriptor ? input.source : input;
  if (typeof source !== "string" || !source || source.length > 4096 || source.includes("\0")) {
    throw new TypeError("Icon source must be a nonempty bounded string");
  }
  const tint = descriptor ? (input.tintColor ?? Color.PrimaryText) : Color.PrimaryText;
  if (typeof tint !== "string" || !/^#(?:[\da-f]{3}|[\da-f]{6}|[\da-f]{8})$/i.test(tint)) {
    throw new TypeError("Icon tintColor must be a hex color");
  }
  const mask = descriptor ? input.mask : null;
  if (mask != null && !Object.values(Image.Mask).includes(mask)) throw new Error("Unsupported image mask");
  let body;
  const named = Object.hasOwn(Icon, source);
  if (named) {
    body = drawings[aliases[source] ?? source];
    if (!body && source.endsWith("Disabled") && drawings[source.slice(0, -8)]) {
      body = `${drawings[source.slice(0, -8)]}<path d="m2 2 20 20"/>`;
    }
    if (!body) {
      const letters = source
        .replace(/([a-z])([A-Z])/g, "$1 $2")
        .split(/\s+/)
        .map((s) => s[0])
        .join("")
        .slice(0, 3);
      body =
        `<rect x="1" y="1" width="22" height="22" rx="4"/><text x="12" y="15" text-anchor="middle" ` +
        `font-family="sans-serif" font-size="8" stroke="none" fill="currentColor">${xml(letters)}</text>`;
    }
  } else {
    if (!path.isAbsolute(source) && !source.includes("/") && !source.includes(".")) {
      throw new Error(`Unknown icon name: ${source}`);
    }
    const filename = asset(source);
    if (!mask && (!descriptor || input.tintColor == null)) return { icon: filename };
    if (descriptor && input.tintColor != null) throw new Error("Tinting local image assets is unsupported");
    const extension = path.extname(filename).toLowerCase().slice(1);
    if (extension === "svg") throw new Error("Masking local SVG assets is unsupported; use raster assets");
    const mime = extension === "jpg" ? "jpeg" : extension;
    const bytes = readBounded(filename);
    const signatures = { png: "89504e470d0a1a0a", jpeg: "ffd8ff", gif: "47494638", webp: "52494646" };
    if (
      !bytes.toString("hex").startsWith(signatures[mime]) ||
      (mime === "webp" && bytes.subarray(8, 12).toString() !== "WEBP")
    ) {
      throw new Error("Invalid raster icon signature");
    }
    body =
      `<image width="24" height="24" preserveAspectRatio="xMidYMid slice" ` +
      `href="data:image/${mime};base64,${bytes.toString("base64")}"/>`;
  }
  const clipping =
    mask === Image.Mask.Circle ? '<circle cx="12" cy="12" r="12"/>' : '<rect width="24" height="24" rx="5"/>';
  const svg =
    `<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24">` +
    `<title>${xml(source)}</title><defs><clipPath id="mask">${clipping}</clipPath></defs>` +
    `<g color="${xml(tint)}" stroke="currentColor" stroke-width="1.7" stroke-linejoin="round" ` +
    `stroke-linecap="round" fill="none"${mask ? ' clip-path="url(#mask)"' : ""}>${body}</g></svg>`;
  const result = { icon: cache(svg) };
  if (named && !mask && (!descriptor || input.tintColor == null) && glyphs[source]) result.glyph = glyphs[source];
  return result;
}
