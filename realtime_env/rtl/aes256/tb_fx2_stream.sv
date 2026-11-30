//=============================================================================
// Testbench: tb_fx2_stream.sv
// Directory: realtime_env/rtl/aes256/
// Description: Plays a recorded host session through aes_fx2_wrapper and a
//              behavioral CY7C68013A in synchronous 8-bit slave FIFO mode, as
//              the firmware of host/fx2_firmware.py sets it up: EP2 OUT and
//              EP6 IN double-buffered 512 B, AUTOOUT, AUTOIN at 512 B, FLAGA =
//              EP2 empty, FLAGB = EP6 full, both active low.
//              realtime_env/host/rtl_sim.py writes the stimulus and checks the
//              answers against the software model.
//
//              The model stops the run on any protocol error: reading an empty
//              EP2, writing a full EP6, a zero-length PKTEND, the wrong FIFOADR,
//              or the FPGA and the FX2LP driving FD at the same time.
//
// +stim=<file>: one "frame" per line: <byte count> <expected reply bytes> <hex bytes>
// +out=<file>:  one line per frame: <byte count> <hex bytes received>
//=============================================================================

`timescale 1ns / 1ps

module tb_fx2_stream #(
    parameter int      KEY_BITS         = 256,
    parameter realtime USB_NS_PER_BYTE  = 25.0,  // 40 MB/s, shared by both directions (USB 2.0 is half duplex)
    parameter int      PKTEND_IDLE_CLKS = 256
);

    localparam int      CLK_FREQ_HZ = 50_000_000;
    localparam time     CLK_PERIOD  = 20ns;
    localparam int      PACKET      = 512;
    localparam int      BUFFERS     = 2;        // Double buffering, as in the firmware
    localparam realtime T_XFLG      = 13.5;     // IFCLK to flags, external IFCLK (CY7C68013A datasheet)
    localparam realtime T_XFD       = 15.0;     // IFCLK to FD
    localparam realtime T_OE        = 10.5;     // SLOE to FD driven or released
    localparam time     REPLY_LIMIT = 20ms;

    logic       clk = 1'b0;
    logic       rst_n = 1'b0;
    logic       fx2_ifclk;
    wire  [7:0] fx2_fd;
    logic       fx2_slrd_n, fx2_slwr_n, fx2_sloe_n, fx2_pktend_n;
    logic [1:0] fx2_fifoadr;
    logic       fx2_flaga = 1'b0;   // EP2 empty
    logic       fx2_flagb = 1'b0;   // EP6 full
    logic       fx2_ready = 1'b0;
    logic       led_busy, led_done;
    logic [4:0] led_unused;

    always #(CLK_PERIOD / 2) clk = ~clk;

    aes_fx2_wrapper #(
        .KEY_BITS(KEY_BITS), .CLK_FREQ_HZ(CLK_FREQ_HZ), .PKTEND_IDLE_CLKS(PKTEND_IDLE_CLKS)
    ) dut (.*);

    //-------------------------------------------------------------------------
    // CY7C68013A slave FIFO model
    //-------------------------------------------------------------------------
    logic [7:0] ep2[$];         // Bytes in EP2 the FIFO side can read
    int         ep2_sizes[$];   // Bytes left in each EP2 buffer, oldest first
    logic [7:0] ep6_open[$];    // The EP6 packet being filled
    logic [7:0] ep6_done[$][$]; // Committed EP6 packets the host has not fetched
    logic [7:0] received[$];    // What the host got back, not written out yet
    int         received_total = 0;
    logic [7:0] fd_shown = 8'h00;
    logic       fx2_oe = 1'b0;
    semaphore   usb_bus = new(1);
    int         reads = 0, writes = 0, pktends = 0;

    assign fx2_fd = fx2_oe ? fd_shown : 8'bz;

    always @(fx2_sloe_n) fx2_oe <= #(T_OE) !fx2_sloe_n;

    // The FPGA must not drive FD while the FX2LP does
    always @(fx2_oe or dut.fd_oe)
        if (fx2_oe && dut.fd_oe) $fatal(1, "FD driven by both the FPGA and the FX2LP at %0t", $time);

    function automatic bit ep6_full();
        return ep6_done.size() >= BUFFERS;
    endfunction

    task automatic commit_ep6();
        ep6_done.push_back(ep6_open);
        ep6_open.delete();
    endtask

    always @(posedge fx2_ifclk) begin
        if (rst_n && fx2_ready) begin
            if (!fx2_slrd_n && !fx2_slwr_n) $fatal(1, "SLRD and SLWR together");
            if (!fx2_slrd_n) begin
                if (fx2_fifoadr != 2'b00) $fatal(1, "SLRD with FIFOADR %b", fx2_fifoadr);
                if (fx2_sloe_n)           $fatal(1, "SLRD while SLOE is high: FD is not driven");
                if (ep2.size() == 0)      $fatal(1, "SLRD on an empty EP2");
                if (fx2_fd !== ep2[0])    $fatal(1, "FD shows %h, EP2 holds %h", fx2_fd, ep2[0]);
                void'(ep2.pop_front());
                ep2_sizes[0]--;
                if (ep2_sizes[0] == 0) void'(ep2_sizes.pop_front());
                reads++;
            end
            if (!fx2_slwr_n) begin
                if (fx2_fifoadr != 2'b10) $fatal(1, "SLWR with FIFOADR %b", fx2_fifoadr);
                if (ep6_full())           $fatal(1, "SLWR on a full EP6");
                if ($isunknown(fx2_fd))   $fatal(1, "SLWR with FD = %h", fx2_fd);
                ep6_open.push_back(fx2_fd);
                if (ep6_open.size() == PACKET) commit_ep6();  // AUTOIN
                writes++;
            end
            if (!fx2_pktend_n) begin
                if (fx2_fifoadr != 2'b10) $fatal(1, "PKTEND with FIFOADR %b", fx2_fifoadr);
                if (ep6_open.size() == 0) $fatal(1, "PKTEND with nothing to send: a zero-length packet");
                if (ep6_full())           $fatal(1, "PKTEND on a full EP6");
                commit_ep6();
                pktends++;
            end
        end
        // Flags and FD follow the edge, from the state the edge left
        begin
            automatic bit empty = (ep2.size() == 0);
            automatic bit full  = ep6_full();
            automatic logic [7:0] head = empty ? 8'hxx : ep2[0];
            fx2_flaga <= #(T_XFLG) !empty;
            fx2_flagb <= #(T_XFLG) !full;
            fd_shown  <= #(T_XFD) head;
        end
    end

    // Host side of EP2 OUT: whole packets, only into a free buffer (otherwise the FX2LP NAKs)
    task automatic host_write(input logic [7:0] data[]);
        int at = 0;
        while (at < data.size()) begin
            automatic int len = (data.size() - at > PACKET) ? PACKET : data.size() - at;
            while (ep2_sizes.size() >= BUFFERS) @(posedge fx2_ifclk);  // A queue size raises no event
            usb_bus.get(1);
            #(len * USB_NS_PER_BYTE);
            usb_bus.put(1);
            // The packet joins EP2 on an IFCLK edge, like every FIFO change
            @(posedge fx2_ifclk);
            for (int i = 0; i < len; i++) ep2.push_back(data[at + i]);
            ep2_sizes.push_back(len);
            at += len;
        end
    endtask

    // Host side of EP6 IN: fetches every committed packet
    initial forever begin
        logic [7:0] packet[$];
        while (ep6_done.size() == 0) @(posedge fx2_ifclk);
        usb_bus.get(1);
        #(ep6_done[0].size() * USB_NS_PER_BYTE);
        usb_bus.put(1);
        @(posedge fx2_ifclk);
        packet = ep6_done.pop_front();
        foreach (packet[i]) received.push_back(packet[i]);
        received_total += packet.size();
    end

    //-------------------------------------------------------------------------
    // Session
    //-------------------------------------------------------------------------
    initial begin
        string stim_path, out_path;
        int    stim, out, count, expected, want_total;
        time   started;

        if (!$value$plusargs("stim=%s", stim_path) || !$value$plusargs("out=%s", out_path))
            $fatal(1, "+stim and +out are required");
        stim = $fopen(stim_path, "r");
        out  = $fopen(out_path, "w");
        if (stim == 0 || out == 0) $fatal(1, "Cannot open the stimulus or the output file");

        #(CLK_PERIOD * 10);
        @(posedge clk);
        rst_n <= 1'b1;
        #(1us);              // The host loads the firmware while IFCLK already runs
        fx2_ready <= 1'b1;
        #(1us);
        started = $time;
        want_total = 0;

        while ($fscanf(stim, "%d %d", count, expected) == 2) begin
            logic [7:0] sent[];
            logic [7:0] answer[];
            sent = new[count];
            for (int i = 0; i < count; i++)
                if ($fscanf(stim, "%x", sent[i]) != 1) $fatal(1, "Stimulus ends inside a frame");

            host_write(sent);
            want_total += expected;
            begin
                automatic time limit = $time + REPLY_LIMIT;
                while (received_total < want_total && $time < limit) #1us;
            end
            if (received_total < want_total)
                $fatal(1, "FX2: %0d of %0d reply bytes arrived", received_total, want_total);
            answer = new[received.size()];
            foreach (answer[i]) answer[i] = received.pop_front();

            $fwrite(out, "%0d", answer.size());
            foreach (answer[i]) $fwrite(out, " %02x", answer[i]);
            $fwrite(out, "\n");
        end

        $fclose(out);
        $fclose(stim);
        $display("FX2 reads=%0d writes=%0d pktends=%0d", reads, writes, pktends);
        $display("STREAM_DONE elapsed_ns=%0d", $time - started);
        $finish;
    end

endmodule
