#property script_show_inputs
// Read-only broker reference. No trading operations.
void OnStart()
{
 if(AccountInfoString(ACCOUNT_SERVER)!="FTMO-Server3" || AccountInfoString(ACCOUNT_CURRENCY)!="USD") { Print("UNAUTHORIZED_TERMINAL"); return; }
 string symbols[]={"ADAUSD","AUDCAD","AUDCHF","AUDJPY","AUDNZD","AUDUSD","AUS200.cash","BTCUSD","CADCHF","CADJPY","CHFJPY","COCOA.c","COFFEE.c","DASHUSD","DOGEUSD","DOTUSD","ETHUSD","EU50.cash","EURAUD","EURCAD","EURCHF","EURGBP","EURJPY","EURNZD","EURUSD","GBPAUD","GBPCAD","GBPCHF","GBPJPY","GBPNZD","GBPUSD","GER40.cash","HK50.cash","JP225.cash","LTCUSD","NEOUSD","NZDCAD","NZDCHF","NZDJPY","NZDUSD","SOYBEAN.c","UK100.cash","UKOIL.cash","US100.cash","US2000.cash","US30.cash","US500.cash","USDCAD","USDCHF","USDJPY","USOIL.cash","WHEAT.c","XAGUSD","XAUUSD","XMRUSD","XPDUSD","XPTUSD","XRPUSD"};
 string fx[]={"EURUSD","GBPUSD","AUDUSD","NZDUSD","USDCAD","USDCHF","USDJPY","USDHKD"};
 int f=FileOpen("FTMO_MQL5_RATES.csv",FILE_WRITE|FILE_CSV|FILE_ANSI|FILE_COMMON,',');
 if(f==INVALID_HANDLE){Print("FILE_FAILED");return;}
 FileWrite(f,"symbol","side","initial_rate","maintenance_rate","rate_ok","volume","entry","exit","margin","profit","margin_ok","profit_ok","fx_pair","fx_before_bid","fx_before_ask","fx_before_msc","fx_after_bid","fx_after_ask","fx_after_msc","leverage","server_time");
 for(int i=0;i<ArraySize(symbols);i++){
  string s=symbols[i]; MqlTick q;
  if(!SymbolInfoTick(s,q)){Print("MISSING ",s);continue;}
  string cur=SymbolInfoString(s,SYMBOL_CURRENCY_PROFIT),pair="";
  for(int k=0;k<ArraySize(fx);k++) if(fx[k]==cur+"USD" || fx[k]=="USD"+cur) pair=fx[k];
  double v=SymbolInfoDouble(s,SYMBOL_VOLUME_MIN),step=SymbolInfoDouble(s,SYMBOL_VOLUME_STEP),hi=SymbolInfoDouble(s,SYMBOL_VOLUME_MAX),tick=SymbolInfoDouble(s,SYMBOL_TRADE_TICK_SIZE);
  for(int j=0;j<2;j++){
   ENUM_ORDER_TYPE side=j==0?ORDER_TYPE_BUY:ORDER_TYPE_SELL;
   double initial=0,maintenance=0;
   bool rate_ok=SymbolInfoMarginRate(s,side,initial,maintenance);
   for(int k=0;k<3;k++){
    double lot=MathMin(v+(k==0?0:k==1?9:99)*step,v+MathFloor((hi-v)/step+1e-8)*step);
    for(int n=0;n<3;n++){
     MqlTick before={},after={}; double margin=0,profit=0;
     if(pair!="") SymbolInfoTick(pair,before);
     double entry=j==0?q.ask:q.bid,exit=entry+tick*(n==0?100:n==1?1000:10000);
     bool mok=OrderCalcMargin(side,s,lot,entry,margin),pok=OrderCalcProfit(side,s,lot,entry,exit,profit);
     if(pair!="") SymbolInfoTick(pair,after);
     FileWrite(f,s,EnumToString(side),initial,maintenance,rate_ok,lot,entry,exit,margin,profit,mok,pok,pair,before.bid,before.ask,before.time_msc,after.bid,after.ask,after.time_msc,AccountInfoInteger(ACCOUNT_LEVERAGE),TimeTradeServer());
    }
   }
  }
 }
 FileClose(f);Print("FTMO_MQL5_RATES_COMPLETE");
}
