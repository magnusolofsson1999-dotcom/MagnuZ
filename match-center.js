/* Football AI 2.5: local-only preferences and validated research summaries. */
(function(root){
"use strict";
const LEAGUES={pl:"Premier League",bl1:"Bundesliga",bl2:"2. Bundesliga",bl3:"3. Liga",ERE:"Eredivisie"};
const KEYS=["home_win","draw","away_win","over_1_5","over_2_5","over_3_5","btts"];
const STORAGE="football-ai.preferences.v1";
function zonedDay(value,zone="Europe/London"){
 const p=Object.fromEntries(new Intl.DateTimeFormat("en-CA",{timeZone:zone,year:"numeric",month:"2-digit",day:"2-digit"}).formatToParts(value).map(x=>[x.type,x.value]));
 return p.year+"-"+p.month+"-"+p.day;
}
function date(value){return typeof value==="string"&&/T.*(?:Z|[+-]\d\d:\d\d)$/.test(value)?new Date(value):new Date(NaN)}
function fresh(d,now){if(!d||d.version!=="1.3"||!Array.isArray(d.leagues))return false;const a=date(d.created_utc),b=date(d.valid_until);return Number.isFinite(+a)&&Number.isFinite(+b)&&a<=now&&now<b&&now-a<86400000&&d.london_day===zonedDay(now)}
function validFixture(m,now){const p=m?.probabilities,k=date(m?.kickoff_utc);return m&&Number.isSafeInteger(m.id)&&m.id>0&&typeof m.home==="string"&&typeof m.away==="string"&&Number.isFinite(+k)&&k>now&&p&&KEYS.every(x=>Number.isFinite(p[x])&&p[x]>=0&&p[x]<=1)&&Math.abs(p.home_win+p.draw+p.away_win-1)<.0001&&p.over_1_5>=p.over_2_5&&p.over_2_5>=p.over_3_5}
const teamKey=(slug,name)=>slug+":"+name;
function flatten(report,now){if(!fresh(report,now))return [];const seen=new Set(),out=[];for(const l of report.leagues){if(!Object.hasOwn(LEAGUES,l.slug)||l.status!=="ok"||l.quality?.status!=="candidate"||!Array.isArray(l.fixtures))continue;for(const m of l.fixtures){if(!validFixture(m,now)||seen.has(l.slug+":"+m.id))continue;seen.add(l.slug+":"+m.id);out.push({...m,slug:l.slug,league:LEAGUES[l.slug],day:zonedDay(date(m.kickoff_utc),"Europe/Stockholm"),teamKeys:[teamKey(l.slug,m.home),teamKey(l.slug,m.away)]})}}return out.sort((a,b)=>date(a.kickoff_utc)-date(b.kickoff_utc)||a.id-b.id)}
function safePrefs(raw){let x;try{x=typeof raw==="string"?JSON.parse(raw):raw}catch(e){x=null}return {favorites:Array.isArray(x?.favorites)?[...new Set(x.favorites.filter(v=>typeof v==="string"&&v.length<=180&&Object.hasOwn(LEAGUES,v.split(":")[0])))].slice(0,100):[],league:Object.hasOwn(LEAGUES,x?.league)?x.league:"all",onlyFavorites:x?.onlyFavorites===true}}
function readPrefs(storage){try{return safePrefs(storage.getItem(STORAGE))}catch(e){return safePrefs(null)}}
function savePrefs(storage,p){try{storage.setItem(STORAGE,JSON.stringify(safePrefs(p)));return true}catch(e){return false}}
const fold=x=>String(x).normalize("NFD").replace(/[\u0300-\u036f]/g,"").toLowerCase();
function filter(rows,opts){const q=fold(opts.query||"").trim(),fav=new Set(opts.favorites||[]);return rows.filter(m=>(!opts.league||opts.league==="all"||m.slug===opts.league)&&(!opts.day||opts.day==="all"||m.day===opts.day)&&(!q||fold(m.home+" "+m.away+" "+m.league).includes(q))&&(!opts.onlyFavorites||m.teamKeys.some(t=>fav.has(t))))}
function toggle(p,key){const x=safePrefs(p);if(x.favorites.includes(key))x.favorites=x.favorites.filter(t=>t!==key);else if(x.favorites.length<100)x.favorites.push(key);return safePrefs(x)}
const api={LEAGUES,KEYS,STORAGE,zonedDay,date,fresh,validFixture,flatten,safePrefs,readPrefs,savePrefs,filter,toggle};
if(typeof module!=="undefined"&&module.exports)module.exports=api;else root.FootballCenter=api;
})(typeof globalThis!=="undefined"?globalThis:this);
