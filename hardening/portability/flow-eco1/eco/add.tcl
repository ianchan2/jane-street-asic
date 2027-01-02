# input_id 96b39af30247bf48743ec6098a22c1f52c983bc0dcb69ddac5d0d5a2c891f36f
# state46 1acfe4946d9cd968073613b68be7eb2e9404967aa27e082bb71fb54070063c68
# state47 233f594a6e99ff7758f04524b01d368bb108fd7bdad1c036c03db3102406bec5
# stage47.def 3bd9d4e18ed27fb97523acc58f9d9f900aaa0a8d5fcdb223dc041eaa5940d333
# stage47.odb c56aeeb0e5bd7de703a5e020fc1e96dd84e31f32b66653c59e789edc7b4e7828
set total 35028
set expected {
    {fix_uio7 sg13cmos5l_dlygate4sd2_1 118080 703080 MX}
    {fix_ui7 sg13cmos5l_dlygate4sd2_1 152160 691740 R0}
    {fix_uio6 sg13cmos5l_dlygate4sd2_1 124320 699300 R0}
    {fix_ui1 sg13cmos5l_dlygate4sd2_1 170880 695520 MX}
    {fix_uio4 sg13cmos5l_dlygate4sd2_1 136800 695520 MX}
    {fix_ui2 sg13cmos5l_dlygate4sd2_1 168000 691740 R0}
    {fix_ui5 sg13cmos5l_dlygate4sd2_1 157440 687960 MX}
    {fix_ui6 sg13cmos5l_dlygate4sd2_1 153600 687960 MX}
    {fix_ui4 sg13cmos5l_dlygate4sd2_1 161280 680400 MX}
    {fix_uio2 sg13cmos5l_dlygate4sd2_1 140640 695520 MX}
    {fix_uio3 sg13cmos5l_dlygate4sd2_1 163680 669060 R0}
    {fix_uio0 sg13cmos5l_dlygate4sd2_1 153600 680400 MX}
    {fix_ui3 sg13cmos5l_dlygate4sd2_1 166560 635040 MX}
    {fix_uio1 sg13cmos5l_dlygate4sd2_1 145440 687960 MX}
    {fix_uio5 sg13cmos5l_dlygate4sd2_1 128640 691740 R0}
    {fix_ui0 sg13cmos5l_dlygate4sd2_1 465120 703080 MX}
    {fix_span sg13cmos5l_buf_8 822240 427140 R0}
    {fix_split_a sg13cmos5l_buf_4 491040 476280 MX}
    {fix_split_b sg13cmos5l_buf_4 487200 464940 R0}
    {fix_table sg13cmos5l_buf_8 552480 446040 MX}
    {fix_margin sg13cmos5l_buf_8 818880 313740 R0}
}
set groups 20
set original(0) {net18}
set driver(0) [list {input18} {sg13cmos5l_buf_2} {X}]
set pins(0) [list [list {input18} {sg13cmos5l_buf_2} {X}] [list {_31678_} {sg13cmos5l_and2_1} {A}]]
set branch(fix_uio7) 0
set load(fix_uio7) [list {_31678_} {sg13cmos5l_and2_1} {A}]
set original(1) {net10}
set driver(1) [list {input10} {sg13cmos5l_buf_2} {X}]
set pins(1) [list [list {input10} {sg13cmos5l_buf_2} {X}] [list {_31708_} {sg13cmos5l_and2_1} {A}]]
set branch(fix_ui7) 1
set load(fix_ui7) [list {_31708_} {sg13cmos5l_and2_1} {A}]
set original(2) {net17}
set driver(2) [list {input17} {sg13cmos5l_buf_2} {X}]
set pins(2) [list [list {input17} {sg13cmos5l_buf_2} {X}] [list {_31676_} {sg13cmos5l_and2_1} {A}]]
set branch(fix_uio6) 2
set load(fix_uio6) [list {_31676_} {sg13cmos5l_and2_1} {A}]
set original(3) {net4}
set driver(3) [list {input4} {sg13cmos5l_buf_2} {X}]
set pins(3) [list [list {input4} {sg13cmos5l_buf_2} {X}] [list {_31698_} {sg13cmos5l_and2_1} {A}]]
set branch(fix_ui1) 3
set load(fix_ui1) [list {_31698_} {sg13cmos5l_and2_1} {A}]
set original(4) {net15}
set driver(4) [list {input15} {sg13cmos5l_buf_2} {X}]
set pins(4) [list [list {input15} {sg13cmos5l_buf_2} {X}] [list {_31679_} {sg13cmos5l_and2_1} {A}]]
set branch(fix_uio4) 4
set load(fix_uio4) [list {_31679_} {sg13cmos5l_and2_1} {A}]
set original(5) {net5}
set driver(5) [list {input5} {sg13cmos5l_buf_2} {X}]
set pins(5) [list [list {input5} {sg13cmos5l_buf_2} {X}] [list {_31695_} {sg13cmos5l_and2_1} {A}]]
set branch(fix_ui2) 5
set load(fix_ui2) [list {_31695_} {sg13cmos5l_and2_1} {A}]
set original(6) {net8}
set driver(6) [list {input8} {sg13cmos5l_buf_2} {X}]
set pins(6) [list [list {input8} {sg13cmos5l_buf_2} {X}] [list {_31704_} {sg13cmos5l_and2_1} {A}]]
set branch(fix_ui5) 6
set load(fix_ui5) [list {_31704_} {sg13cmos5l_and2_1} {A}]
set original(7) {net9}
set driver(7) [list {input9} {sg13cmos5l_buf_2} {X}]
set pins(7) [list [list {input9} {sg13cmos5l_buf_2} {X}] [list {_31707_} {sg13cmos5l_and2_1} {A}]]
set branch(fix_ui6) 7
set load(fix_ui6) [list {_31707_} {sg13cmos5l_and2_1} {A}]
set original(8) {net7}
set driver(8) [list {input7} {sg13cmos5l_buf_2} {X}]
set pins(8) [list [list {input7} {sg13cmos5l_buf_2} {X}] [list {_31703_} {sg13cmos5l_and2_1} {A}]]
set branch(fix_ui4) 8
set load(fix_ui4) [list {_31703_} {sg13cmos5l_and2_1} {A}]
set original(9) {net13}
set driver(9) [list {input13} {sg13cmos5l_buf_2} {X}]
set pins(9) [list [list {input13} {sg13cmos5l_buf_2} {X}] [list {_31674_} {sg13cmos5l_and2_1} {A}]]
set branch(fix_uio2) 9
set load(fix_uio2) [list {_31674_} {sg13cmos5l_and2_1} {A}]
set original(10) {net14}
set driver(10) [list {input14} {sg13cmos5l_buf_2} {X}]
set pins(10) [list [list {input14} {sg13cmos5l_buf_2} {X}] [list {_31675_} {sg13cmos5l_and2_1} {A}]]
set branch(fix_uio3) 10
set load(fix_uio3) [list {_31675_} {sg13cmos5l_and2_1} {A}]
set original(11) {net11}
set driver(11) [list {input11} {sg13cmos5l_buf_2} {X}]
set pins(11) [list [list {input11} {sg13cmos5l_buf_2} {X}] [list {_31670_} {sg13cmos5l_and2_1} {A}]]
set branch(fix_uio0) 11
set load(fix_uio0) [list {_31670_} {sg13cmos5l_and2_1} {A}]
set original(12) {net6}
set driver(12) [list {input6} {sg13cmos5l_buf_2} {X}]
set pins(12) [list [list {input6} {sg13cmos5l_buf_2} {X}] [list {_31696_} {sg13cmos5l_and2_1} {A}]]
set branch(fix_ui3) 12
set load(fix_ui3) [list {_31696_} {sg13cmos5l_and2_1} {A}]
set original(13) {net12}
set driver(13) [list {input12} {sg13cmos5l_buf_2} {X}]
set pins(13) [list [list {input12} {sg13cmos5l_buf_2} {X}] [list {_31671_} {sg13cmos5l_and2_1} {A}]]
set branch(fix_uio1) 13
set load(fix_uio1) [list {_31671_} {sg13cmos5l_and2_1} {A}]
set original(14) {net16}
set driver(14) [list {input16} {sg13cmos5l_buf_2} {X}]
set pins(14) [list [list {input16} {sg13cmos5l_buf_2} {X}] [list {_31680_} {sg13cmos5l_and2_1} {A}]]
set branch(fix_uio5) 14
set load(fix_uio5) [list {_31680_} {sg13cmos5l_and2_1} {A}]
set original(15) {net2098}
set driver(15) [list {wire2098} {sg13cmos5l_buf_2} {X}]
set pins(15) [list [list {_38915_} {sg13cmos5l_dfrbpq_1} {D}] [list {wire2098} {sg13cmos5l_buf_2} {X}]]
set branch(fix_ui0) 15
set load(fix_ui0) [list {_38915_} {sg13cmos5l_dfrbpq_1} {D}]
set original(16) {_16336_}
set driver(16) [list {_29695_} {sg13cmos5l_o21ai_1} {Y}]
set pins(16) [list [list {_29701_} {sg13cmos5l_a22oi_1} {A1}] [list {_29695_} {sg13cmos5l_o21ai_1} {Y}]]
set branch(fix_span) 16
set load(fix_span) [list {_29701_} {sg13cmos5l_a22oi_1} {A1}]
set original(17) {_16627_}
set driver(17) [list {_30019_} {sg13cmos5l_nor4_2} {Y}]
set pins(17) [list [list {_30326_} {sg13cmos5l_a21oi_1} {A1}] [list {_30325_} {sg13cmos5l_nand2_1} {A}] [list {_30020_} {sg13cmos5l_nand4_1} {D}] [list {_30019_} {sg13cmos5l_nor4_2} {Y}]]
set branch(fix_split_a) 17
set load(fix_split_a) [list {_30325_} {sg13cmos5l_nand2_1} {A}]
set branch(fix_split_b) 17
set load(fix_split_b) [list {_30326_} {sg13cmos5l_a21oi_1} {A1}]
set original(18) {_16382_}
set driver(18) [list {_29746_} {sg13cmos5l_o21ai_1} {Y}]
set pins(18) [list [list {_29747_} {sg13cmos5l_and2_1} {B}] [list {_29746_} {sg13cmos5l_o21ai_1} {Y}]]
set branch(fix_table) 18
set load(fix_table) [list {_29747_} {sg13cmos5l_and2_1} {B}]
set original(19) {_06595_}
set driver(19) [list {_35249_} {sg13cmos5l_a221oi_1} {Y}]
set pins(19) [list [list {wire768} {sg13cmos5l_buf_2} {A}] [list {_35249_} {sg13cmos5l_a221oi_1} {Y}]]
set branch(fix_margin) 19
set load(fix_margin) [list {wire768} {sg13cmos5l_buf_2} {A}]
set match {^(fix_uio7|fix_ui7|fix_uio6|fix_ui1|fix_uio4|fix_ui2|fix_ui5|fix_ui6|fix_ui4|fix_uio2|fix_uio3|fix_uio0|fix_ui3|fix_uio1|fix_uio5|fix_ui0|fix_span|fix_split_a|fix_split_b|fix_table|fix_margin)$}
# Require a separately pinned source ODB, read.tcl, libraries and SDC.
if {![file isdirectory changed] || [llength [glob -nocomplain changed/*]]} {error "need empty changed/"}
set f [open sites.txt r]
set rows [split [string trim [read $f]] "\n"]
close $f
if {$rows ne [list {*}$expected]} {error "sites mismatch"}
source read.tcl
set block [ord::get_db_block]
set db [ord::get_db]
proc valid {obj name} {
    if {$obj eq "" || $obj eq "NULL"} {error "missing $name"}
    return $obj
}
proc target {owner master pin} {
    global block
    set i [valid [$block findInst $owner] $owner]
    if {[[$i getMaster] getName] ne $master} {error "wrong master $owner"}
    return [valid [$i findITerm $pin] $owner/$pin]
}
proc terminals {net expected} {
    set actual {}
    foreach term [$net getITerms] {
        lappend actual [list [[$term getInst] getName] [[$term getMTerm] getName]]
    }
    if {[llength [$net getBTerms]] || [lsort $actual] ne [lsort $expected]} {
        error "connectivity [$net getName] $actual"
    }
}
if {[$block getName] ne "tt_um_ianchan2_proto" || [llength [$block getInsts]] != $total} {error "wrong database"}
# Validate complete original fanout, including siblings, before touching the database.
for {set a 0} {$a<$groups} {incr a} {
    set src [target {*}$driver($a)]
    set par($a) [valid [$src getNet] $original($a)]
    if {[$par($a) getName] ne $original($a)} {error "net changed $original($a)"}
    if {[$par($a) getSigType] ne "SIGNAL"} {error "non-signal parent $original($a)"}
    set oldwire($a) [valid [$par($a) getWire] $original($a)]
    set kept($a) {}
    foreach triple $pins($a) {
        lassign $triple i m p
        target $i $m $p
        lappend kept($a) [list $i $p]
    }
    terminals $par($a) $kept($a)
}
foreach row $rows {
    lassign $row key cell x y orient
    set a $branch($key)
    set master($key) [valid [$db findMaster $cell] $cell]
    set dst($key) [target {*}$load($key)]
    lassign $load($key) i m p
    set moved($key) [list $i $p]
    set at [lsearch -exact $kept($a) $moved($key)]
    if {$at<0 || [[$dst($key) getNet] getName] ne $original($a)} {error "sink mismatch $key"}
    set kept($a) [lreplace $kept($a) $at $at [list $key A]]
}
for {set a 0} {$a<$groups} {incr a} {
    odb::dbWire_destroy $oldwire($a)
}
foreach row $rows {
    lassign $row key cell x y orient
    set a $branch($key)
    set leaf [format "%s_out" $key]
    set sub($key) [valid [odb::dbNet_create $block $leaf] $key]
    set buf [valid [odb::dbInst_create $block $master($key) $key] $cell]
    odb::dbITerm_connect [$buf findITerm A] $par($a)
    odb::dbITerm_disconnect $dst($key)
    odb::dbITerm_connect $dst($key) $sub($key)
    odb::dbITerm_connect [$buf findITerm X] $sub($key)
    $buf setOrient $orient
    $buf setLocation $x $y
    $buf setPlacementStatus PLACED
    puts "BRANCH $key [$par($a) getName] [$sub($key) getName] [lindex $driver($a) 0] $x $y $orient"
}
add_global_connection -net VPWR -inst_pattern $match -pin_pattern {^VDD$} -power
add_global_connection -net VGND -inst_pattern $match -pin_pattern {^VSS$} -ground
global_connect
proc audit_hold {} {
    global block rows groups par sub moved kept total
    if {[llength [$block getInsts]]!=$total+[llength $rows]} {error "changed cell count"}
    for {set a 0} {$a<$groups} {incr a} {terminals $par($a) $kept($a)}
    foreach row $rows {
        lassign $row key cell x y orient
        if {[$sub($key) getSigType] ne "SIGNAL"} {error "non-signal leaf $key"}
        terminals $sub($key) [list [list $key X] $moved($key)]
        foreach {pin net} {VDD VPWR VSS VGND} {
            set power [target $key $cell $pin]
            if {![$power isSpecial] || [[$power getNet] getName] ne $net} {error "rail $key/$pin"}
        }
    }
}
audit_hold
set rc [check_placement -verbose]
if {$rc ne "" && $rc ne "0"} {error "placement $rc"}
set_routing_layers -signal Metal2-Metal4 -clock Metal2-Metal4
set_global_routing_layer_adjustment * 0.3
set_macro_extension 0
set_propagated_clock [all_clocks]
global_route -congestion_iterations 50 -verbose
audit_hold
set top changed/tt_um_ianchan2_proto
write_verilog $top.nl.v
write_verilog -include_pwr_gnd $top.pnl.v
write_def $top.def
write_db $top.odb
puts "LOCAL_ECO_DONE"
