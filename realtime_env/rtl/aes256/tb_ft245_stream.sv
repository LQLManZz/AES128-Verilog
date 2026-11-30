//=============================================================================
// Testbench: tb_ft245_stream.sv
// Directory: realtime_env/rtl/aes256/
// Description: Plays a recorded host session through aes_ft245_wrapper and a
//              behavioral FT232H in FT245 FIFO mode, synchronous (SYNC_FIFO=1,
//              CLKOUT 60 MHz) or asynchronous (SYNC_FIFO=0). The FT232H holds
//              1 KB each way; the host moves 512 B USB packets, and fetches a
//              short packet on SIWU# or when its latency timer runs out.
//              realtime_env/host/rtl_sim.py writes the stimulus and checks the
//              answers against the software model.
//
//              The model stops the run on any protocol error it can see:
//              synchronous - RD# without OE# set up a clock earlier, RD# and WR#
//              together, X on the bus at a write, both sides driving the bus;
//              asynchronous - a strobe while its flag is high, strobes shorter
//              than 30 ns, write data moving within 5 ns of WR#.
//              Timing numbers: DS_FT2232H (FT_000061 v2.21) Tables 4.1 and 4.2.
//
// +stim=<file>: one "frame" per line: <byte count> <expected reply bytes> <hex bytes>
// +out=<file>:  one line per frame: <byte count> <hex bytes received>
//=============================================================================

`timescale 1ps / 1ps

module tb_ft245_stream #(
    parameter int      KEY_BITS        = 256,
    parameter bit      SYNC_FIFO       = 1'b1,
    parameter realtime USB_NS_PER_BYTE = 25.0,    // 40 MB/s, shared by both directions (USB 2.0 is half duplex)
    parameter realtime LATENCY_NS      = 1.0e6    // Latency timer, 1 ms as ft245_link sets it
);

    localparam realtime CLK_NS     = 20.0;        // Board oscillator
    localparam realtime FT_CLK_NS  = 16.667;      // CLKOUT
    localparam int      BUFFER     = 1024;        // FT232H RX and TX buffers
    localparam int      PACKET     = 512;
    localparam realtime T_CO       = 7.15;        // CLKOUT to flags and data (max)
    localparam realtime T_OE       = 7.15;        // OE# to data driven or released
    localparam realtime T_RD_DATA  = 14.0;        // Async: RD# falling to data
    localparam realtime T_FLAG     = 14.0;        // Async: strobe to RXF#/TXE# high
    localparam realtime T_FLAG_OFF = 49.0;        // Async: flag high at least this long after the strobe
    localparam realtime T_STROBE   = 30.0;        // Async: shortest RD#/WR#
    localparam realtime T_WR_SU    = 5.0;         // Async: data before WR# falls, and after it rises
    localparam time     REPLY_LIMIT = 20ms;

    logic       clk = 1'b0;
    logic       rst_n = 1'b0;
    logic       ft_clkout = 1'b0;
    logic       clkout_on = 1'b0;
    wire  [7:0] ft_data;
    logic       ft_rxf_n = 1'b1;
    logic       ft_txe_n = 1'b1;
    logic       ft_rd_n, ft_wr_n, ft_siwu_n;
    wire        ft_oe_n;
    logic       led_busy, led_done;
    logic [4:0] led_unused;

    always #(CLK_NS * 1ns / 2) clk = ~clk;
    always #(FT_CLK_NS * 1ns / 2) ft_clkout = clkout_on ? ~ft_clkout : 1'b0;

    aes_ft245_wrapper #(
        .KEY_BITS(KEY_BITS), .SYNC_FIFO(SYNC_FIFO)
    ) dut (
        .clk(clk), .rst_n(rst_n), .ft_clk(ft_clkout), .ft_data(ft_data),
        .ft_rxf_n(ft_rxf_n), .ft_txe_n(ft_txe_n), .ft_rd_n(ft_rd_n), .ft_wr_n(ft_wr_n),
        .ft_oe_n(ft_oe_n), .ft_siwu_n(ft_siwu_n),
        .led_busy(led_busy), .led_done(led_done), .led_unused(led_unused)
    );

    //-------------------------------------------------------------------------
    // FT232H buffers and the host behind them
    //-------------------------------------------------------------------------
    logic [7:0] rx_buf[$];      // Host to FPGA
    logic [7:0] tx_buf[$];      // FPGA to host
    logic [7:0] received[$];    // What the host got, not written out yet
    int         received_total = 0;
    bit         flush = 1'b0;   // SIWU# seen
    event       session_done;
    semaphore   usb_bus = new(1);
    int         reads = 0, writes = 0, siwus = 0, short_packets = 0;

    logic [7:0] bus_shown = 8'h00;
    logic       ft_drives = 1'b0;

    assign ft_data = ft_drives ? bus_shown : 8'bz;

    always @(ft_drives or dut.data_oe)
        if (ft_drives && dut.data_oe) $fatal(1, "Data bus driven by both the FPGA and the FT232H at %0t", $time);

    always @(negedge ft_siwu_n) if (rst_n) begin
        flush = 1'b1;
        siwus++;
    end

    task automatic host_write(input logic [7:0] data[]);
        int at = 0;
        while (at < data.size()) begin
            automatic int len = (data.size() - at > PACKET) ? PACKET : data.size() - at;
            while (BUFFER - rx_buf.size() < len) #(10ns);   // The FT232H NAKs while full
            usb_bus.get(1);
            #(len * USB_NS_PER_BYTE * 1ns);
            usb_bus.put(1);
            for (int i = 0; i < len; i++) rx_buf.push_back(data[at + i]);
            at += len;
        end
    endtask

    // The host keeps a bulk IN read pending: whole packets at once, a short one on SIWU# or the timer
    initial forever begin
        automatic realtime waited = 0;
        automatic int len;
        while (tx_buf.size() < PACKET && !(tx_buf.size() > 0 && (flush || waited >= LATENCY_NS))) begin
            if (tx_buf.size() == 0) flush = 1'b0;  // SIWU# on an empty buffer: a zero-length packet
            #(100ns);
            waited += 100.0;
        end
        flush = 1'b0;
        len = (tx_buf.size() < PACKET) ? tx_buf.size() : PACKET;
        if (len < PACKET) short_packets++;
        usb_bus.get(1);
        #(len * USB_NS_PER_BYTE * 1ns);
        usb_bus.put(1);
        for (int i = 0; i < len; i++) received.push_back(tx_buf.pop_front());
        received_total += len;
    end

    //-------------------------------------------------------------------------
    // FIFO side, synchronous: everything moves on CLKOUT rising
    //-------------------------------------------------------------------------
    generate if (SYNC_FIFO) begin : g_sync
        logic oe_seen = 1'b0;   // OE# was low at the previous edge
        logic [7:0] data_seen;  // The bus at the previous edge, while the FPGA drove it
        logic       fpga_seen = 1'b0;

        // The watchdog lets the engine run once CLKOUT does, and resets it when CLKOUT stops
        initial begin
            wait (clkout_on);
            #(5us);
            if (!dut.g_sync.alive || !dut.link_rst_n) $fatal(1, "CLKOUT runs but the engine is held in reset");
            @(session_done);
            clkout_on <= 1'b0;
            #(3us);
            if (dut.link_rst_n !== 1'b0) $fatal(1, "CLKOUT stopped but the engine is not in reset");
            $display("FT245 sync: engine reset 3 us after CLKOUT stopped");
            $finish;
        end

        always @(ft_oe_n) ft_drives <= #(T_OE * 1ns) (ft_oe_n === 1'b0);

        always @(posedge ft_clkout) begin
            if (!ft_rd_n && !ft_wr_n) $fatal(1, "RD# and WR# low together at %0t", $time);
            if (!ft_rd_n && !ft_rxf_n) begin
                if (!oe_seen)                 $fatal(1, "RD# low without OE# a clock earlier at %0t", $time);
                if (dut.data_oe)              $fatal(1, "RD# while the FPGA drives the bus at %0t", $time);
                void'(rx_buf.pop_front());
                reads++;
            end
            if (!ft_wr_n && !ft_txe_n) begin
                if (!dut.data_oe || ft_drives) $fatal(1, "WR# while the FPGA does not own the bus at %0t", $time);
                if ($isunknown(ft_data))       $fatal(1, "WR# with data %h at %0t", ft_data, $time);
                // aes_ft245.sdc times ft_data over two clocks: it must not change in the last one
                if (!fpga_seen || ft_data !== data_seen)
                    $fatal(1, "WR# takes data %h set less than two clocks before, at %0t", ft_data, $time);
                tx_buf.push_back(ft_data);
                writes++;
            end
            oe_seen   = (ft_oe_n === 1'b0);
            data_seen = ft_data;
            fpga_seen = dut.data_oe;
            // Flags and data follow the edge, from the state the edge left
            ft_rxf_n  <= #(T_CO * 1ns) (rx_buf.size() == 0);
            ft_txe_n  <= #(T_CO * 1ns) (tx_buf.size() >= BUFFER);
            bus_shown <= #(T_CO * 1ns) ((rx_buf.size() != 0) ? rx_buf[0] : 8'hxx);
        end

    //-------------------------------------------------------------------------
    // FIFO side, asynchronous: the strobes are the clock
    //-------------------------------------------------------------------------
    end else begin : g_async
        realtime rd_fell, wr_fell, wr_rose, data_moved = 0;
        bit      rd_busy = 1'b0, wr_busy = 1'b0;    // Flag forced high by a strobe

        always @(ft_data) data_moved = $realtime;

        // Flags show the buffers whenever no strobe holds them high
        always #(5ns) begin
            if (!rd_busy) ft_rxf_n = (rx_buf.size() == 0);
            if (!wr_busy) ft_txe_n = (tx_buf.size() >= BUFFER);
        end

        always @(negedge ft_rd_n) if (rst_n) begin
            if (ft_rxf_n)     $fatal(1, "RD# fell while RXF# is high at %0t", $time);
            if (dut.data_oe)  $fatal(1, "RD# while the FPGA drives the bus at %0t", $time);
            rd_fell = $realtime;
            rd_busy = 1'b1;
            bus_shown <= 8'hxx;
            ft_drives <= #(1ns) 1'b1;
            bus_shown <= #(T_RD_DATA * 1ns) rx_buf[0];
        end

        always @(posedge ft_rd_n) if (rst_n && rd_busy) begin
            if ($realtime - rd_fell < T_STROBE * 1000) $fatal(1, "RD# pulse %0t ps", $realtime - rd_fell);
            void'(rx_buf.pop_front());
            reads++;
            ft_drives <= #(1ns) 1'b0;
            ft_rxf_n  <= #(1ns) 1'b1;
            #(T_FLAG_OFF * 1ns);
            rd_busy = 1'b0;
        end

        always @(negedge ft_wr_n) if (rst_n) begin
            if (ft_txe_n)        $fatal(1, "WR# fell while TXE# is high at %0t", $time);
            if (!dut.data_oe)    $fatal(1, "WR# while the FPGA does not drive the bus at %0t", $time);
            if ($realtime - data_moved < T_WR_SU * 1000) $fatal(1, "Write data set up only %0t ps", $realtime - data_moved);
            wr_fell = $realtime;
            wr_busy = 1'b1;
            ft_txe_n <= #(T_FLAG * 1ns) 1'b1;
        end

        always @(posedge ft_wr_n) if (rst_n && wr_busy) begin
            if ($realtime - wr_fell < T_STROBE * 1000) $fatal(1, "WR# pulse %0t ps", $realtime - wr_fell);
            if (data_moved > wr_fell)  $fatal(1, "Write data moved during WR# at %0t", $time);
            if ($isunknown(ft_data))   $fatal(1, "WR# with data %h at %0t", ft_data, $time);
            tx_buf.push_back(ft_data);
            writes++;
            wr_rose = $realtime;
            #(T_WR_SU * 1ns);
            if (data_moved > wr_rose)  $fatal(1, "Write data held less than %0g ns after WR#", T_WR_SU);
            #((T_FLAG_OFF - T_WR_SU) * 1ns);
            wr_busy = 1'b0;
        end
    end endgenerate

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

        #(200ns);
        rst_n <= 1'b1;
        #(1us);
        // The host sets the bit mode: CLKOUT starts, and the engine leaves reset behind it
        clkout_on <= SYNC_FIFO;
        #(6us);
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
                while (received_total < want_total && $time < limit) #(1us);
            end
            if (received_total < want_total)
                $fatal(1, "FT245: %0d of %0d reply bytes arrived", received_total, want_total);
            answer = new[received.size()];
            foreach (answer[i]) answer[i] = received.pop_front();

            $fwrite(out, "%0d", answer.size());
            foreach (answer[i]) $fwrite(out, " %02x", answer[i]);
            $fwrite(out, "\n");
        end

        $fclose(out);
        $fclose(stim);
        $display("FT245 %s reads=%0d writes=%0d siwu=%0d short_packets=%0d",
                 SYNC_FIFO ? "sync" : "async", reads, writes, siwus, short_packets);
        $display("STREAM_DONE elapsed_ns=%0d", ($time - started) / 1ns);
        if (SYNC_FIFO) -> session_done;
        else $finish;
    end

endmodule
