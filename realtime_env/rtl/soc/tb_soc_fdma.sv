// Self-checking TB of aes_gcm_soc_wrapper_fdma (Verilator 5: verilator --binary --timing --top-module tb_soc_fdma ...).
// The CPU side writes registers over the AXI4 slave; the engine moves each message through an AXI4
// memory model with random latency and backpressure. Checks data, tag, 4 KB bursts, and that the
// engine never stalls a burst (RREADY and WVALID stay high inside a burst), then runs one message
// over the window (CPU path) to check the engine hands the IP back.
`timescale 1ns/1ps
module tb_soc_fdma;
  logic ACLK=0, ARESETN=0; always #4 ACLK=~ACLK;   // 125 MHz
  // CPU side (AXI4 slave of the wrapper)
  logic [7:0] AWID=0,BID,ARID=0,RID; logic [37:0] AWADDR=0,ARADDR=0; logic [7:0] AWLEN=0,ARLEN=0;
  logic [2:0] AWSIZE=2, ARSIZE=2; logic [7:0] WSTRB=8'hFF;
  logic AWVALID=0,AWREADY,WLAST=0,WVALID=0,WREADY,BVALID,BREADY=1,ARVALID=0,ARREADY,RLAST,RVALID,RREADY=1,irq;
  logic [63:0] WDATA=0,RDATA; logic [1:0] BRESP,RRESP; logic [3:0] led;
  // memory side (AXI4 master of the wrapper)
  logic [7:0] mAWID, mARID, mBID=0, mRID=0; logic [31:0] mAWADDR, mARADDR; logic [7:0] mAWLEN, mARLEN;
  logic [2:0] mAWSIZE, mARSIZE, mAWPROT, mARPROT; logic [1:0] mAWBURST, mARBURST, mBRESP=0, mRRESP=0;
  logic mAWLOCK, mARLOCK; logic [3:0] mAWCACHE, mARCACHE, mAWQOS, mARQOS;
  logic mAWVALID, mAWREADY=0, mWLAST, mWVALID, mWREADY=0, mBVALID=0, mBREADY, mARVALID, mARREADY=0;
  logic mRLAST=0, mRVALID=0, mRREADY; logic [63:0] mWDATA, mRDATA=0; logic [7:0] mWSTRB;

  aes_gcm_soc_wrapper_fdma #(.TIMEOUT(300)) dut(.ACLK,.ARESETN,.AWID,.AWADDR,.AWLEN,.AWSIZE,.AWBURST(2'd1),.AWVALID,.AWREADY,
    .WDATA,.WSTRB,.WLAST,.WVALID,.WREADY,.BID,.BRESP,.BVALID,.BREADY,.ARID,.ARADDR,.ARLEN,.ARSIZE,
    .ARBURST(2'd1),.ARVALID,.ARREADY,.RID,.RDATA,.RRESP,.RLAST,.RVALID,.RREADY,
    .INIT_AWID(mAWID),.INIT_AWADDR(mAWADDR),.INIT_AWLEN(mAWLEN),.INIT_AWSIZE(mAWSIZE),.INIT_AWBURST(mAWBURST),
    .INIT_AWLOCK(mAWLOCK),.INIT_AWCACHE(mAWCACHE),.INIT_AWPROT(mAWPROT),.INIT_AWQOS(mAWQOS),
    .INIT_AWVALID(mAWVALID),.INIT_AWREADY(mAWREADY),.INIT_WDATA(mWDATA),.INIT_WSTRB(mWSTRB),.INIT_WLAST(mWLAST),
    .INIT_WVALID(mWVALID),.INIT_WREADY(mWREADY),.INIT_BID(mBID),.INIT_BRESP(mBRESP),.INIT_BVALID(mBVALID),.INIT_BREADY(mBREADY),
    .INIT_ARID(mARID),.INIT_ARADDR(mARADDR),.INIT_ARLEN(mARLEN),.INIT_ARSIZE(mARSIZE),.INIT_ARBURST(mARBURST),
    .INIT_ARLOCK(mARLOCK),.INIT_ARCACHE(mARCACHE),.INIT_ARPROT(mARPROT),.INIT_ARQOS(mARQOS),
    .INIT_ARVALID(mARVALID),.INIT_ARREADY(mARREADY),.INIT_RID(mRID),.INIT_RDATA(mRDATA),.INIT_RRESP(mRRESP),
    .INIT_RLAST(mRLAST),.INIT_RVALID(mRVALID),.INIT_RREADY(mRREADY),.irq,.led);
  int errs=0;

  // ---------------- memory model ----------------
  logic [7:0] mem [logic [31:0]];
  int rd_bursts=0, wr_bursts=0, wr_bytes=0;
  logic [15:0] exp_attr = 16'h0033;   // DMA_ATTR the engine must put on AxCACHE/AxPROT
  function automatic void burst_check(string ch, logic [31:0] a, logic [7:0] len, logic [2:0] size, logic [1:0] b);
    if (size!==3 || b!==1 || a[3:0]!==0) begin errs++; $display("  %s burst size %0d burst %0d addr %h", ch, size, b, a); end
    if ((a & 32'hFFF) + (len+1)*8 > 4096) begin errs++; $display("  %s burst crosses 4 KB: %h len %0d", ch, a, len); end
    if (len > 15) begin errs++; $display("  %s burst too long: %0d", ch, len); end
  endfunction
  // read channel: one burst at a time, random latency, beats back to back or with gaps
  initial forever begin
    logic [31:0] a; logic [7:0] len;
    @(negedge ACLK);
    mARREADY = ($urandom%3)==0;
    #1 if (mARVALID && mARREADY) begin
      a = mARADDR; len = mARLEN; burst_check("read", a, len, mARSIZE, mARBURST); rd_bursts++;
      if ({mARPROT, mARCACHE} !== {exp_attr[10:8], exp_attr[3:0]}) begin errs++; $display("  ARPROT/ARCACHE %h %h", mARPROT, mARCACHE); end
      @(negedge ACLK); mARREADY = 0;
      repeat ($urandom%20) @(negedge ACLK);
      for (int i=0;i<=len;i++) begin
        while ($urandom%4==0) @(negedge ACLK);
        begin  // whole-word assignment: Verilator does not wake combinational logic on part-selects driven here
          logic [63:0] d;
          for (int k=0;k<8;k++) d[8*k+:8] = mem.exists(a+8*i+k) ? mem[a+8*i+k] : 8'hxx;
          mRDATA = d;
        end
        mRLAST = (i==len); mRVALID = 1;
        #1 if (!mRREADY) begin errs++; $display("  RREADY low inside a read burst"); end
        while (!mRREADY) begin @(negedge ACLK); #1; end
        @(negedge ACLK); mRVALID = 0; mRLAST = 0;
      end
    end
  end
  // write channel
  initial forever begin
    logic [31:0] a; logic [7:0] len;
    @(negedge ACLK);
    mAWREADY = ($urandom%3)==0;
    #1 if (mAWVALID && mAWREADY) begin
      a = mAWADDR; len = mAWLEN; burst_check("write", a, len, mAWSIZE, mAWBURST); wr_bursts++;
      if ({mAWPROT, mAWCACHE} !== {exp_attr[14:12], exp_attr[7:4]}) begin errs++; $display("  AWPROT/AWCACHE %h %h", mAWPROT, mAWCACHE); end
      @(negedge ACLK); mAWREADY = 0;
      for (int i=0;i<=len;i++) begin
        mWREADY = ($urandom%3)!=0; #1
        if (!mWVALID) begin errs++; $display("  WVALID low inside a write burst"); end
        while (!(mWVALID && mWREADY)) begin @(negedge ACLK); mWREADY = ($urandom%3)!=0; #1; end
        if (mWSTRB!==8'hFF || mWLAST!==(i==len)) begin errs++; $display("  W beat %0d strb %h last %b", i, mWSTRB, mWLAST); end
        for (int k=0;k<8;k++) mem[a+8*i+k] = mWDATA[8*k+:8];
        wr_bytes += 8;
        @(negedge ACLK); mWREADY = 0;
      end
      repeat ($urandom%5) @(negedge ACLK);
      mBVALID = 1; #1 while (!mBREADY) begin @(negedge ACLK); #1; end
      @(negedge ACLK); mBVALID = 0;
    end
  end

  // ---------------- CPU side ----------------
  task automatic wr32(input [37:0] a, input [31:0] d);
    @(negedge ACLK); AWADDR=a; AWLEN=0; AWSIZE=2; AWVALID=1;
    #1 while(!AWREADY) begin @(negedge ACLK); #1; end
    @(negedge ACLK); AWVALID=0;
    WDATA = a[2] ? {d, 32'h0} : {32'h0, d}; WSTRB = a[2] ? 8'hF0 : 8'h0F; WLAST=1; WVALID=1;
    #1 while(!WREADY) begin @(negedge ACLK); #1; end
    @(negedge ACLK); WVALID=0; WLAST=0;
    #1 while(!BVALID) begin @(negedge ACLK); #1; end
    @(negedge ACLK);
  endtask
  task automatic rd32(input [37:0] a, output [31:0] d);
    @(negedge ACLK); ARADDR=a; ARLEN=0; ARSIZE=2; ARVALID=1;
    #1 while(!ARREADY) begin @(negedge ACLK); #1; end
    @(negedge ACLK); ARVALID=0;
    #1 while(!RVALID) begin @(negedge ACLK); #1; end
    d = a[2] ? RDATA[63:32] : RDATA[31:0];
    @(negedge ACLK);
  endtask

  int cpu_path=0;   // 1: move the message through the window instead of the engine
  int base_pick=0;
  logic [31:0] src_alias=0, dst_alias=0;   // added to the nc0 addresses: c0 = -0x4000_0000, wcb = +0x1000_0000
  // Same signature as tb_soc.sv so tb_soc_vectors.svh can be reused: 64-bit little-endian words
  task automatic run_case(int id, logic [127:0] key, logic [95:0] iv, logic [127:0] tag, bit mode, bit bad,
                          logic [63:0] aad[], int na, logic [63:0] din[], logic [63:0] dout[], int nd);
    logic [31:0] src, dst, st, t[4]; logic [63:0] w;
    // buffers in udmabuf-ddr-nc0, placed so bursts must split at 4 KB boundaries
    src = 32'hC800_0000 + 32'h1000*(base_pick%4) + 32'hFF0 - 16*(base_pick%7);
    dst = 32'hC810_0000 + 32'h1000*(base_pick%3) + 32'hFE0 - 16*(base_pick%5);
    base_pick++;
    src += src_alias; dst += dst_alias;
    mem.delete();
    for (int i=0;i<2*na;i++) for (int k=0;k<8;k++) mem[src+8*i+k] = aad[i][8*k+:8];
    for (int i=0;i<2*nd;i++) for (int k=0;k<8;k++) mem[src+16*na+8*i+k] = din[i][8*k+:8];
    wr32(38'h00, {31'b0,mode} | 32'h10);
    wr32(38'h10,key[127:96]); wr32(38'h14,key[95:64]); wr32(38'h18,key[63:32]); wr32(38'h1C,key[31:0]);
    wr32(38'h20,iv[95:64]); wr32(38'h24,iv[63:32]); wr32(38'h28,iv[31:0]);
    if (mode) begin wr32(38'h30,tag[127:96]); wr32(38'h34,tag[95:64]); wr32(38'h38,tag[63:32]); wr32(38'h3C,tag[31:0]); end
    wr32(38'h800, na); wr32(38'h804, nd);
    if (!cpu_path) begin
      wr32(38'h810, src); wr32(38'h814, 0); wr32(38'h818, dst); wr32(38'h81C, 0);
      wr32(38'h820, 1);
      do rd32(38'h820, st); while (st[0] || !st[1]);
      if (st[2]) begin errs++; $display("case%0d engine error", id); end
      for (int i=0;i<2*nd;i++) begin
        for (int k=0;k<8;k++) w[8*k+:8] = mem.exists(dst+8*i+k) ? mem[dst+8*i+k] : 8'hxx;
        if (w!==dout[i]) begin errs++; $display("case%0d word%0d %h vs %h",id,i,w,dout[i]); break; end
      end
    end else begin   // CPU path: whole message in, then read out (fits the IP FIFO for small cases)
      for (int i=0;i<2*(na+nd);i++) begin
        w = i < 2*na ? aad[i] : din[i-2*na];
        wr32(38'h40000 + 8*i, w[31:0]); wr32(38'h40000 + 8*i + 4, w[63:32]);
      end
      for (int i=0;i<2*nd;i++) begin
        rd32(38'h80000 + 8*i, w[31:0]); rd32(38'h80000 + 8*i + 4, w[63:32]);
        if (w!==dout[i]) begin errs++; $display("case%0d cpu word%0d %h vs %h",id,i,w,dout[i]); break; end
      end
    end
    do rd32(38'h04, st); while (!(mode ? st[9] : st[8]));
    if (!mode) begin
      rd32(38'h40,t[0]); rd32(38'h44,t[1]); rd32(38'h48,t[2]); rd32(38'h4C,t[3]);
      if ({t[0],t[1],t[2],t[3]}!==tag) begin errs++; $display("case%0d tag %h want %h",id,{t[0],t[1],t[2],t[3]},tag); end
      else $display("case%0d enc %0d AAD + %0d PT blocks via %s: data and tag OK",id,na,nd,cpu_path?"CPU":"engine");
    end else if (st[10]!==!bad) begin errs++; $display("case%0d verify %b",id,st[10]); end
    else $display("case%0d dec via %s: verify_pass=%b as expected",id,cpu_path?"CPU":"engine",st[10]);
    rd32(38'h808, st); if (st!==0) begin errs++; $display("case%0d ERRORS=%h",id,st); end
    wr32(38'h0C, 32'h1F);
  endtask
  `include "tb_soc_vectors.svh"
  initial begin
    logic [31:0] st;
    repeat(4) @(negedge ACLK); ARESETN=1;
    case0(); case1(); case2(); case3(); case4();
    case2(); case0();
    cpu_path=1; $display("-- CPU path after the engine"); case0(); case3();
    cpu_path=0; $display("-- engine again"); case1(); case4();
    // a misaligned start is refused at once
    wr32(38'h810, 32'hC800_0008); wr32(38'h820, 1); rd32(38'h820, st);
    if (st[2:0]!==3'b110) begin errs++; $display("misaligned start status %b", st[2:0]); end
    // an address outside the buffer is refused at once, with no bus access
    begin automatic int rb = rd_bursts, wb = wr_bursts;
      wr32(38'h800, 0); wr32(38'h804, 1); wr32(38'h810, 32'h8000_0000); wr32(38'h820, 1); rd32(38'h820, st);
      if (st[2:0]!==3'b110 || rd_bursts!=rb || wr_bursts!=wb) begin errs++; $display("out-of-buffer start status %b", st[2:0]); end
      else $display("out-of-buffer DMA_SRC refused, no bus access");
    end
    // abort: the IP soft-reset so it takes nothing, the engine stays busy until DMA_CTRL bit 1
    wr32(38'h00, 4); wr32(38'h800, 0); wr32(38'h804, 40);
    wr32(38'h810, 32'hC800_0000); wr32(38'h818, 32'hC810_0000); wr32(38'h820, 1);
    repeat(2000) @(posedge ACLK);
    rd32(38'h820, st);
    if (st[2:0]!==3'b001) begin errs++; $display("stuck engine status %b, want 001", st[2:0]); end
    wr32(38'h820, 2);
    do rd32(38'h820, st); while (st[0]);
    if (st[2:0]!==3'b110) begin errs++; $display("abort status %b, want 110", st[2:0]); end
    else $display("abort of a stuck engine: done + error");
    wr32(38'h00, 4);
    case1();
    // aes_soc_fdma3: VERSION, DMA_ATTR, and the c0 / wcb aliases of the buffer
    rd32(38'h83C, st); if (st !== 3) begin errs++; $display("VERSION %0d", st); end
    rd32(38'h824, st); if (st !== 32'h0033) begin errs++; $display("DMA_ATTR reset %h", st); end
    exp_attr = 16'h2F1E; wr32(38'h824, exp_attr); rd32(38'h824, st);
    if (st !== 32'h2F1E) begin errs++; $display("DMA_ATTR %h", st); end
    $display("-- dst in the cached alias (0x88xx_xxxx), AxCACHE/AxPROT from DMA_ATTR"); dst_alias = 32'hC000_0000; case0(); case3();
    $display("-- src in the write-combine alias (0xD8xx_xxxx), dst cached"); src_alias = 32'h1000_0000; case1(); case4();
    $display("-- src cached, dst write-combine"); src_alias = 32'hC000_0000; dst_alias = 32'h1000_0000; case2();
    src_alias = 0; dst_alias = 0; exp_attr = 16'h0033; wr32(38'h824, exp_attr);
    // edges: each alias is exactly 32 MiB; a message that runs past one, or starts between them, is refused
    begin automatic int rb = rd_bursts, wb = wr_bursts;
      automatic logic [31:0] bad [6] = '{32'h89FF_FFF0, 32'hD9FF_FFF0, 32'hC9FF_FFF0, 32'h8A00_0000, 32'h87FF_FFF0, 32'hD7FF_FFF0};
      wr32(38'h800, 0); wr32(38'h804, 2); wr32(38'h814, 0); wr32(38'h81C, 0);
      foreach (bad[i]) for (int d = 0; d < 2; d++) begin
        wr32(38'h810, d ? 32'hC800_0000 : bad[i]); wr32(38'h818, d ? bad[i] : 32'hC810_0000);
        wr32(38'h820, 1); rd32(38'h820, st);
        if (st[2:0] !== 3'b110) begin errs++; $display("%s %h accepted, status %b", d ? "dst" : "src", bad[i], st[2:0]); end
      end
      // the last block of each alias is still inside: 1 PT block at its top 16 bytes is accepted (IP soft-reset: abort it)
      wr32(38'h00, 4); wr32(38'h804, 1); wr32(38'h810, 32'h89FF_FFF0); wr32(38'h818, 32'hD9FF_FFF0); wr32(38'h820, 1);
      rd32(38'h820, st); if (st[2:0] === 3'b110) begin errs++; $display("top block of the aliases refused"); end
      wr32(38'h820, 2); do rd32(38'h820, st); while (st[0]);
      wr32(38'h00, 4);
      if (rd_bursts > rb + 1 || wr_bursts != wb) begin errs++; $display("refused starts touched the bus: %0d %0d", rd_bursts - rb, wr_bursts - wb); end
      else $display("alias edges: 12 refused with no bus access, top block accepted");
    end
    case1();
    $display("bursts: %0d read, %0d write, %0d bytes written", rd_bursts, wr_bursts, wr_bytes);
    $display("DONE errs=%0d", errs); $finish;
  end
  initial begin #20000000 $display("TIMEOUT"); $finish; end
endmodule
