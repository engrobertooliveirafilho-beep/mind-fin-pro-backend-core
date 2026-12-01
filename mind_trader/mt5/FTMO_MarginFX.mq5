// Read-only supplementary margin evidence; no trading operations.
void OnStart(){
 if(AccountInfoString(ACCOUNT_SERVER)!="FTMO-Server3" || AccountInfoString(ACCOUNT_CURRENCY)!="USD") return;
 string symbols[]={"AUDCAD","AUDCHF","AUDJPY","AUDNZD","AUDUSD","AUS200.cash","CADCHF","CADJPY","CHFJPY","EU50.cash","EURAUD","EURCAD","EURCHF","EURGBP","EURJPY","EURNZD","EURUSD","GBPAUD","GBPCAD","GBPCHF","GBPJPY","GBPNZD","GBPUSD","GER40.cash","HK50.cash","JP225.cash","NZDCAD","NZDCHF","NZDJPY","NZDUSD","UK100.cash"};
 string fx[]={"EURUSD","GBPUSD","AUDUSD","NZDUSD","USDCAD","USDCHF","USDJPY","USDHKD"};
 int f=FileOpen("FTMO_MARGIN_FX.csv",FILE_WRITE|FILE_CSV|FILE_ANSI|FILE_COMMON,',');
 if(f==INVALID_HANDLE)return;
 FileWrite(f,"symbol","side","currency","mode","contract_size","volume","entry","rate","leverage","margin","fx_pair","bid_before","ask_before","tick_before","bid_after","ask_after","tick_after","server_before","server_after","ok");
 for(int i=0;i<ArraySize(symbols);i++){
  string s=symbols[i],cur=SymbolInfoString(s,SYMBOL_CURRENCY_MARGIN),pair="";
  for(int j=0;j<ArraySize(fx);j++)if(fx[j]==cur+"USD" || fx[j]=="USD"+cur)pair=fx[j];
  if(pair=="")continue;
  double lo=SymbolInfoDouble(s,SYMBOL_VOLUME_MIN),step=SymbolInfoDouble(s,SYMBOL_VOLUME_STEP),hi=SymbolInfoDouble(s,SYMBOL_VOLUME_MAX);
  for(int j=0;j<2;j++){
   ENUM_ORDER_TYPE side=j==0?ORDER_TYPE_BUY:ORDER_TYPE_SELL;
   double rate=0,maintenance=0;
   if(!SymbolInfoMarginRate(s,side,rate,maintenance))continue;
   for(int k=0;k<3;k++){
    MqlTick q={},a={},b={};
    double v=MathMin(lo+(k==0?0:k==1?9:99)*step,lo+MathFloor((hi-lo)/step+1e-8)*step),margin=0;
    if(!SymbolInfoTick(s,q)||!SymbolInfoTick(pair,a))continue;
    double entry=j==0?q.ask:q.bid;
    datetime t1=TimeTradeServer();
    bool ok=OrderCalcMargin(side,s,v,entry,margin);
    datetime t2=TimeTradeServer();
    if(!SymbolInfoTick(pair,b))continue;
    FileWrite(f,s,EnumToString(side),cur,SymbolInfoInteger(s,SYMBOL_TRADE_CALC_MODE),SymbolInfoDouble(s,SYMBOL_TRADE_CONTRACT_SIZE),v,entry,rate,AccountInfoInteger(ACCOUNT_LEVERAGE),margin,pair,a.bid,a.ask,a.time_msc,b.bid,b.ask,b.time_msc,t1,t2,ok);
   }
  }
 }
 FileClose(f);Print("FTMO_MARGIN_FX_COMPLETE");
 int g=FileOpen("FTMO_PROFIT_FX_SUPPLEMENT.csv",FILE_WRITE|FILE_CSV|FILE_ANSI|FILE_COMMON,',');
 if(g==INVALID_HANDLE)return;
 FileWrite(g,"symbol","side","volume","entry","exit","profit","fx_pair","bid_before","ask_before","tick_before","bid_after","ask_after","tick_after","server_before","server_after","mono_before","mono_after","ok");
 string targets[]={"EURGBP","UK100.cash"};
 for(int i=0;i<ArraySize(targets);i++){
  string s=targets[i],pair="GBPUSD";
  double lo=SymbolInfoDouble(s,SYMBOL_VOLUME_MIN),step=SymbolInfoDouble(s,SYMBOL_VOLUME_STEP),hi=SymbolInfoDouble(s,SYMBOL_VOLUME_MAX),tick=SymbolInfoDouble(s,SYMBOL_TRADE_TICK_SIZE);
  for(int j=0;j<2;j++)for(int k=0;k<3;k++)for(int n=0;n<3;n++){
   ENUM_ORDER_TYPE side=j==0?ORDER_TYPE_BUY:ORDER_TYPE_SELL;
   MqlTick q={},a={},b={};
   if(!SymbolInfoTick(s,q)||!SymbolInfoTick(pair,a))continue;
   double v=MathMin(lo+(k==0?0:k==1?9:99)*step,lo+MathFloor((hi-lo)/step+1e-8)*step);
   double entry=j==0?q.ask:q.bid,exit=entry+tick*(n==0?100:n==1?1000:10000),profit=0;
   datetime t1=TimeTradeServer();
   ulong m1=GetTickCount64();
   bool ok=OrderCalcProfit(side,s,v,entry,exit,profit);
   ulong m2=GetTickCount64();
   datetime t2=TimeTradeServer();
   if(!SymbolInfoTick(pair,b))continue;
   FileWrite(g,s,EnumToString(side),v,entry,exit,profit,pair,a.bid,a.ask,a.time_msc,b.bid,b.ask,b.time_msc,t1,t2,m1,m2,ok);
  }
 }
 FileClose(g);Print("FTMO_PROFIT_FX_SUPPLEMENT_COMPLETE");
}
